"""Run service: submission, status, detail, listing, cancellation.

Submission is where the service's promises are enforced, in order:
the provider and model must be known, the suites must exist, the run
must fit the size limit, the key must have daily tasks left, the
judge must be able to score the whole run when judging is asked for,
and the submitter's key must be accepted by the provider. A run that
fails any of those is refused with a plain message, never silently
queued. A run that passes is stored with its encrypted key and a
queued job, so a restart never loses it.
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import quotas
from ..config import Settings
from ..database import Database
from ..engine import providers
from ..engine.gates import evaluate_gate
from ..engine.tasks import suite_version
from ..dbmodels import ApiKey, AuditEvent, Job, Run, User
from ..schemas import (
    GateSummary,
    RunDetailResponse,
    RunStatusResponse,
    RunSubmitRequest,
    RunSubmitResponse,
)
from ..security import KeyVault
from ..taskstore import load_service_tasks, task_by_id
from .store_access import get_store


def _tasks_for_request(settings: Settings, payload: RunSubmitRequest):
    """The tasks a submission asks for, filtered by suite and id."""
    tasks = load_service_tasks(settings)
    if payload.suites:
        wanted = set(payload.suites)
        known = {t.suite for t in tasks}
        unknown = wanted - known
        if unknown:
            raise HTTPException(
                status_code=400,
                detail=f"unknown suite: {', '.join(sorted(unknown))}",
            )
        tasks = [t for t in tasks if t.suite in wanted]
    if payload.task_ids:
        wanted_ids = set(payload.task_ids)
        by_id = {t.id: t for t in tasks}
        missing = wanted_ids - set(by_id)
        if missing:
            raise HTTPException(
                status_code=400,
                detail=f"unknown task id: {', '.join(sorted(missing))}",
            )
        tasks = [by_id[task_id] for task_id in payload.task_ids]
    return tasks


def _fingerprint(payload: RunSubmitRequest) -> str:
    """Payload identity for idempotency, excluding the model key."""
    data = payload.model_dump(exclude={"model_api_key"})
    return hashlib.sha256(
        json.dumps(data, sort_keys=True).encode()
    ).hexdigest()


def _replay(session: Session, key_row, idempotency_key,
            payload) -> RunSubmitResponse | None:
    if not idempotency_key:
        return None
    existing = (
        session.query(Run)
        .filter_by(
            created_by_key_id=key_row.id,
            idempotency_key=idempotency_key,
        )
        .first()
    )
    if existing is None:
        return None
    if (existing.org_id or None) != (getattr(key_row, "org_id", None) or None):
        raise HTTPException(
            status_code=409,
            detail="Idempotency-Key was already used in another "
            "organisation",
        )
    if existing.idempotency_fingerprint != _fingerprint(payload):
        raise HTTPException(
            status_code=409,
            detail="Idempotency-Key was already used with a "
            "different run payload",
        )
    return RunSubmitResponse(
        run_id=existing.id, status=existing.status,
        tasks=existing.total_tasks, queue_position=0,
        model=existing.model, provider=existing.provider,
        config=existing.config, judge_enabled=existing.judge_enabled,
        judge_model=existing.judge_model,
        visibility=existing.visibility or "private",
    )


def submit_run(session: Session, settings: Settings, database: Database,
               vault: KeyVault, judge_service, key_row: ApiKey,
               payload: RunSubmitRequest,
               idempotency_key: str | None = None) -> RunSubmitResponse:
    """Validate and store a run. Raises HTTPException on any refusal."""
    replay = _replay(session, key_row, idempotency_key, payload)
    if replay is not None:
        return replay
    if getattr(key_row, "user_id", None) and not key_row.is_admin:
        owner = session.get(User, key_row.user_id)
        if owner is None or not owner.is_active:
            raise HTTPException(status_code=403, detail="account is not active")
        if not owner.email_verified_at:
            raise HTTPException(
                status_code=403,
                detail="verify your email before submitting evaluation runs",
            )
    recent = (
        session.query(Run)
        .filter(
            Run.created_by_key_id == key_row.id,
            Run.created_at >= time.time() - 60,
        )
        .count()
    )
    if recent >= settings.submissions_per_minute:
        raise HTTPException(
            status_code=429,
            detail="submission rate limit reached for this key; "
            "retry after 60 seconds",
            headers={"Retry-After": "60"},
        )
    try:
        providers.validate_model(payload.provider, payload.model)
    except providers.ModelError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    tasks = _tasks_for_request(settings, payload)
    if not tasks:
        raise HTTPException(
            status_code=400, detail="no tasks match that filter"
        )
    if len(tasks) > settings.max_tasks_per_run:
        raise HTTPException(
            status_code=400,
            detail=f"run has {len(tasks)} tasks, the limit is "
            f"{settings.max_tasks_per_run}",
        )
    used_today = quotas.key_tasks_today(session, key_row.id)
    if used_today + len(tasks) > key_row.daily_task_cap:
        raise HTTPException(
            status_code=429,
            detail=f"daily task cap reached for this key: {used_today} of "
            f"{key_row.daily_task_cap} tasks already submitted today, "
            f"this run needs {len(tasks)} more. Come back tomorrow.",
        )
    try:
        judge_model = judge_service.validate_model(payload.judge_model)
    except (ValueError, AttributeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if payload.judge:
        if not judge_service.available():
            raise HTTPException(
                status_code=400,
                detail="no judge key is configured on this service, so "
                "judged runs are off. Submit with judge=false for "
                "deterministic scoring only.",
            )
        if not judge_service.can_spend(len(tasks)):
            remaining = judge_service.usage()["remaining"]
            raise HTTPException(
                status_code=429,
                detail=f"judge daily cap nearly spent: {remaining} judge "
                f"calls left today, this run needs {len(tasks)}. Submit "
                f"with judge=false for deterministic scoring only, or "
                f"wait until tomorrow.",
            )
    try:
        providers.endpoint_for(payload.provider, payload.base_url)
    except providers.ModelError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    key_check = providers.validate_key(
        payload.provider, payload.model_api_key, payload.base_url
    )
    if key_check is False:
        raise HTTPException(
            status_code=400,
            detail="the provider rejected the model key. Check the key "
            "and the provider, then submit again.",
        )
    # Encrypt before booking anything, so a vault failure cannot
    # consume usage for a run that was never stored.
    encrypted_key = vault.encrypt(payload.model_api_key)
    tenant_key = quotas.tenant_key_for(key_row)
    tenant_cap = max(settings.default_key_daily_task_cap,
                     key_row.daily_task_cap)
    # One transaction books tenant, judge and key usage and stores
    # the run, its job and the audit event. Any failure rolls the
    # whole thing back, so usage is refunded in full and no run or
    # job is left half stored. Reservations used to commit one by
    # one before the run existed, which consumed a day of usage
    # when the run insert then failed.
    try:
        if not quotas.reserve_tenant_tasks_capped(
            session, tenant_key, len(tasks), tenant_cap, commit=False
        ):
            session.rollback()
            used = quotas.tenant_tasks_today(session, tenant_key)
            raise HTTPException(
                status_code=429,
                detail=f"daily task cap reached for this workspace: {used} of "
                f"{tenant_cap} tasks already submitted today, this run needs "
                f"{len(tasks)} more. Creating more API keys does not raise "
                "the workspace cap.",
            )
        judge_reserved = 0
        if payload.judge:
            if not quotas.reserve_judge_calls(
                session, settings.judge_daily_cap, len(tasks),
                commit=False,
            ):
                session.rollback()
                remaining = judge_service.usage()["remaining"]
                raise HTTPException(
                    status_code=429,
                    detail=f"judge daily cap nearly spent: {remaining} "
                    f"judge calls left today, this run needs "
                    f"{len(tasks)}. Submit with judge=false for "
                    "deterministic scoring only, or wait until tomorrow.",
                )
            judge_reserved = len(tasks)
        if not quotas.reserve_key_tasks_capped(
            session, key_row.id, len(tasks), key_row.daily_task_cap,
            commit=False,
        ):
            session.rollback()
            used_today = quotas.key_tasks_today(session, key_row.id)
            raise HTTPException(
                status_code=429,
                detail=f"daily task cap reached for this key: {used_today} of "
                f"{key_row.daily_task_cap} tasks already submitted today, "
                f"this run needs {len(tasks)} more. Come back tomorrow.",
            )
        run_id = uuid.uuid4().hex[:12]
        now = time.time()
        run = Run(
            id=run_id,
            name=payload.name or f"{payload.model} run",
            model=payload.model,
            provider=payload.provider,
            base_url=payload.base_url,
            suites=sorted({t.suite for t in tasks}),
            suite_version=suite_version(tasks),
            task_ids=[t.id for t in tasks],
            config=payload.config,
            status="queued",
            judge_model=judge_model if payload.judge else None,
            judge_enabled=payload.judge,
            visibility="public" if payload.public else "private",
            idempotency_key=idempotency_key,
            idempotency_fingerprint=(
                _fingerprint(payload) if idempotency_key else None
            ),
            judge_reserved=judge_reserved,
            judge_reservation_day=(
                quotas.today_utc() if judge_reserved else None
            ),
            created_by_key_id=key_row.id,
            created_by_user_id=getattr(key_row, "user_id", None),
            org_id=getattr(key_row, "org_id", None),
            total_tasks=len(tasks),
            done_tasks=0,
            byok_key_enc=encrypted_key,
            created_at=now,
        )
        session.add(run)
        # Flush the parent row before adding the job. Without a
        # relationship between Run and Job, SQLAlchemy may emit the
        # jobs insert first, and Postgres then rejects it because
        # the runs row it references does not exist yet. That was
        # the live private run 500. SQLite tests missed it because
        # foreign keys were not enforced there.
        session.flush()
        session.add(
            Job(
                run_id=run_id, status="queued", attempts=0,
                created_at=now, updated_at=now,
            )
        )
        session.add(
            AuditEvent(
                run_id=run_id,
                org_id=getattr(key_row, "org_id", None),
                user_id=getattr(key_row, "user_id", None),
                event="run_submitted",
                detail=(
                    f"model={payload.model} "
                    f"provider={payload.provider} "
                    f"tasks={len(tasks)} config={payload.config} "
                    f"judge={payload.judge} key={key_row.name}"
                ),
                created_at=now,
            )
        )
        session.commit()
    except HTTPException:
        raise
    except IntegrityError:
        # Rollback refunds every reservation above. A concurrent
        # submission with the same Idempotency-Key is the expected
        # integrity failure here; replay that run instead of 500.
        session.rollback()
        replay = _replay(session, key_row, idempotency_key, payload)
        if replay is not None:
            return replay
        raise
    except Exception:
        session.rollback()
        raise
    queued_ahead = (
        session.query(Job)
        .filter(Job.status == "queued", Job.created_at < now)
        .count()
    )
    return RunSubmitResponse(
        run_id=run_id,
        status="queued",
        tasks=len(tasks),
        queue_position=queued_ahead,
        model=payload.model,
        provider=payload.provider,
        config=payload.config,
        judge_enabled=payload.judge,
        judge_model=judge_model if payload.judge else None,
        visibility="public" if payload.public else "private",
    )


def run_status_dict(run: Run) -> RunStatusResponse:
    return RunStatusResponse(
        run_id=run.id,
        name=run.name,
        model=run.model,
        provider=run.provider,
        suites=list(run.suites or []),
        suite_version=run.suite_version,
        config=run.config,
        status=run.status,
        gate=run.gate,
        judge_model=run.judge_model,
        judge_enabled=run.judge_enabled,
        visibility=run.visibility or "private",
        total_tasks=run.total_tasks,
        done_tasks=run.done_tasks,
        error=run.error,
        created_at=run.created_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
    )


def get_run_status(session: Session, run_id: str) -> RunStatusResponse | None:
    run = session.get(Run, run_id)
    if run is None:
        return None
    return run_status_dict(run)


def get_run_detail(session: Session, database: Database,
                   settings: Settings, run_id: str) -> RunDetailResponse | None:
    run = session.get(Run, run_id)
    if run is None:
        return None
    store = get_store(database)
    results = store.get_results(run_id)
    gate = None
    if results or run.status in ("finished", "interrupted", "failed"):
        # A terminal run always reports its gate, even when a quota
        # hit stopped it before any task was scored.
        verdict = evaluate_gate(results)
        gate = GateSummary(
            passed=verdict.passed,
            mean_combined=verdict.mean_combined,
            pass_rate=verdict.pass_rate,
            safety_failures=verdict.safety_failures,
            hallucinations=verdict.hallucinations,
            errors=verdict.errors,
            reasons=verdict.reasons,
        )
    return RunDetailResponse(
        run=run_status_dict(run),
        gate=gate,
        results=results,
        results_total=len(results),
        reviews=store.get_reviews(run_id),
        audit=store.get_audit(run_id),
    )


def list_runs(session: Session, status: str | None = None,
              model: str | None = None, limit: int = 50,
              offset: int = 0, key=None
              ) -> tuple[list[RunStatusResponse], int]:
    query = session.query(Run).order_by(Run.created_at.desc())
    if key is None:
        query = query.filter(Run.visibility == "public")
    elif not getattr(key, "is_admin", False):
        from ..dbmodels import Membership
        org_ids=[]
        if getattr(key,'user_id',None):
            org_ids=[m.org_id for m in session.query(Membership).filter_by(user_id=key.user_id).all()]
        query = query.filter(
            (Run.visibility == "public") | (Run.created_by_key_id == key.id)
            | (Run.created_by_user_id == key.user_id if getattr(key,'user_id',None) else False)
            | (Run.org_id.in_(org_ids) if org_ids else False)
        )
    if status:
        query = query.filter(Run.status == status)
    if model:
        query = query.filter(Run.model == model)
    total = query.count()
    rows = query.offset(offset).limit(limit).all()
    return [run_status_dict(r) for r in rows], total


def cancel_run(session: Session, database: Database,
               run_id: str) -> RunStatusResponse | None:
    """Cancel a run that has not started yet. A running run cannot be
    stopped cleanly mid task, so only a queued run can be cancelled;
    anything else is refused by the caller checking the status."""
    run = session.get(Run, run_id)
    if run is None:
        return None
    if run.status != "queued":
        raise HTTPException(
            status_code=409,
            detail=f"only a queued run can be cancelled, this run is "
            f"{run.status}",
        )
    job = session.query(Job).filter_by(run_id=run_id).first()
    if job is not None:
        job.status = "failed"
        job.last_error = "cancelled by submitter before start"
        job.updated_at = time.time()
    run.status = "failed"
    run.error = "cancelled by submitter before start"
    run.finished_at = time.time()
    session.commit()
    quotas.release_judge_reservation(session, run)
    store = get_store(database)
    store.audit(run_id, "run_cancelled", "cancelled before start")
    store.wipe_byok_key(run_id)
    return run_status_dict(run)


def task_for_review(settings: Settings, task_id: str):
    return task_by_id(settings, task_id)
