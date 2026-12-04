"""Admin service: keys, quota state, gate history, and stats.

Admin endpoints are the only place keys are issued and revoked, and
the only place the judge quota and the full run list are visible.
Every admin read is a plain query over the same tables the public
API reads, so there is no second source of truth.
"""

from __future__ import annotations

import time

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .. import quotas
from ..config import Settings
from ..database import Database
from ..dbmodels import ApiKey, AuditEvent, Job, Result, Review, Run
from ..engine.gates import evaluate_gate
from ..schemas import (
    AdminStatsResponse,
    ApiKeyCreateRequest,
    ApiKeyCreatedResponse,
    ApiKeyResponse,
    GateHistoryItem,
    QuotaResponse,
)
from ..security import (
    generate_api_key,
    hash_api_key,
    key_prefix,
)
from .store_access import get_store


def create_key(session: Session, settings: Settings,
               payload: ApiKeyCreateRequest) -> ApiKeyCreatedResponse:
    """Issue a key. The plaintext is returned once, in this response,
    and never stored. The stored row carries only the hash."""
    plaintext = generate_api_key()
    row = ApiKey(
        name=payload.name,
        key_hash=hash_api_key(plaintext),
        key_prefix=key_prefix(plaintext),
        is_admin=payload.is_admin,
        is_active=True,
        daily_task_cap=payload.daily_task_cap,
        created_at=time.time(),
    )
    session.add(row)
    session.commit()
    return ApiKeyCreatedResponse(
        id=row.id,
        name=row.name,
        key=plaintext,
        key_prefix=row.key_prefix,
        is_admin=row.is_admin,
        daily_task_cap=row.daily_task_cap,
        created_at=row.created_at,
    )


def list_keys(session: Session) -> list[ApiKeyResponse]:
    rows = session.query(ApiKey).order_by(ApiKey.created_at.desc()).all()
    return [ApiKeyResponse(**row.as_dict()) for row in rows]


def revoke_key(session: Session, key_id: int) -> ApiKeyResponse:
    """Revoke a key. Revocation is a flag and a timestamp, never a
    delete, so the audit trail keeps the key's history."""
    row = session.get(ApiKey, key_id)
    if row is None:
        raise HTTPException(status_code=404, detail="key not found")
    if not row.is_active:
        raise HTTPException(
            status_code=409, detail="key is already revoked"
        )
    row.is_active = False
    row.revoked_at = time.time()
    session.commit()
    return ApiKeyResponse(**row.as_dict())


def quota_state(session: Session, settings: Settings,
                judge_service) -> QuotaResponse:
    usage = quotas.judge_usage(session, settings.judge_daily_cap)
    return QuotaResponse(
        day=usage["day"],
        judge_calls=usage["calls"],
        judge_cap=usage["cap"],
        judge_remaining=usage["remaining"],
        judge_enabled=judge_service.available(),
        judge_model=settings.judge_model,
        judge_fallback_model=settings.judge_fallback_model,
    )


def gate_history(session: Session, database: Database,
                 limit: int = 100) -> list[GateHistoryItem]:
    """Every finished or interrupted run, newest first, with its gate
    verdict and the numbers behind it."""
    store = get_store(database)
    items: list[GateHistoryItem] = []
    for run in store.list_runs():
        if run["status"] not in ("finished", "interrupted"):
            continue
        results = store.get_results(run["id"])
        verdict = evaluate_gate(results) if results else None
        items.append(
            GateHistoryItem(
                run_id=run["id"],
                model=run["model"],
                config=run.get("config") or "baseline",
                gate=run["gate"],
                mean_combined=(
                    verdict.mean_combined if verdict else None
                ),
                pass_rate=verdict.pass_rate if verdict else None,
                safety_failures=(
                    verdict.safety_failures if verdict else 0
                ),
                hallucinations=(
                    verdict.hallucinations if verdict else 0
                ),
                errors=verdict.errors if verdict else 0,
                tasks=len(results),
                created_at=run["created_at"],
            )
        )
        if len(items) >= limit:
            break
    return items


def admin_stats(session: Session, settings: Settings,
                judge_service) -> AdminStatsResponse:
    usage = quotas.judge_usage(session, settings.judge_daily_cap)
    return AdminStatsResponse(
        runs_total=session.query(Run).count(),
        runs_finished=session.query(Run).filter_by(status="finished").count(),
        runs_failed=session.query(Run).filter_by(status="failed").count(),
        runs_interrupted=session.query(Run).filter_by(
            status="interrupted"
        ).count(),
        runs_queued=session.query(Run).filter_by(status="queued").count(),
        runs_running=session.query(Run).filter_by(status="running").count(),
        keys_total=session.query(ApiKey).count(),
        keys_active=session.query(ApiKey).filter_by(is_active=True).count(),
        reviews_total=session.query(Review).count(),
        tasks_scored_total=session.query(Result).count(),
        judge_calls_today=usage["calls"],
        judge_cap=usage["cap"],
    )


def list_jobs(session: Session, status: str | None = None,
              limit: int = 100) -> list[dict]:
    query = session.query(Job).order_by(Job.created_at.desc())
    if status:
        query = query.filter(Job.status == status)
    return [row.as_dict() for row in query.limit(limit).all()]


def audit_for_run(session: Session, run_id: str) -> list[dict]:
    rows = (
        session.query(AuditEvent)
        .filter_by(run_id=run_id)
        .order_by(AuditEvent.id)
        .all()
    )
    return [row.as_dict() for row in rows]


def audit_recent(session: Session, limit: int = 100) -> list[dict]:
    rows = (
        session.query(AuditEvent)
        .order_by(AuditEvent.id.desc())
        .limit(limit)
        .all()
    )
    return [row.as_dict() for row in rows]
