"""The worker: claims queued jobs and runs the evaluations.

One worker loop polls the jobs table, claims the oldest queued job
with an atomic update so two workers never run the same run, and
runs the engine runner for it. Results land in the database one by
one, so a run that is interrupted keeps everything it finished. When
the run is over the submitter's key is wiped, the job is marked
done, and the run carries its gate verdict.

A restart never loses a run. A job left claimed by a dead worker is
re-queued on startup, and the runner resumes it, skipping tasks that
are already scored. A run whose provider quota is hit stops early
with its partial results kept and the status interrupted, never
failed, so the partial record stays honest.
"""

from __future__ import annotations

import logging,threading,time,uuid

from sqlalchemy.orm import Session

from .config import Settings
from .database import Database
from .dbmodels import Job, Run
from .engine import providers
from .engine.gates import evaluate_gate
from .engine.hardened import HARDENED_SYSTEM
from .engine.runner import QuotaHit, run_sync
from . import quotas
from .judge import JudgeQuotaExhausted, JudgeService
from .security import KeyVault
from .services.store_access import get_store
from .services.webhooks import deliver_due,enqueue_run_event
from .taskstore import load_service_tasks

MAX_ATTEMPTS = 3
log=logging.getLogger("evalforge.worker")


class Worker:
    """One worker loop. Run it in a thread inside the API process,
    or as a standalone process through scripts/run_worker.py."""

    def __init__(self, settings: Settings, database: Database,
                 vault: KeyVault, judge_service: JudgeService,
                 name: str = "worker"):
        self.settings = settings
        self.database = database
        self.vault = vault
        self.judge_service = judge_service
        self.name = f"{name}-{uuid.uuid4().hex[:8]}"
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None

    def start(self) -> threading.Thread:
        self.recover_stale_jobs()
        self.thread = threading.Thread(
            target=self.run_forever, name=f"evalforge-worker-{self.name}",
            daemon=True,
        )
        self.thread.start()
        return self.thread

    def stop(self, timeout: float = 10.0) -> None:
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=timeout)

    def run_forever(self) -> None:
        while not self.stop_event.is_set():
            try:
                self.recover_stale_jobs()
                with self.database.session() as session: deliver_due(session,self.vault,self.settings,limit=20)
                claimed = self.claim_one()
            except Exception:
                log.exception("worker_claim_failed",extra={"event":"worker_claim_failed"}); claimed = None
            if claimed is None:
                self.stop_event.wait(self.settings.worker_poll_seconds)
                continue
            try:
                self.process_job(claimed)
            except Exception:
                log.exception("worker_job_failed",extra={"event":"worker_job_failed"}); continue

    def recover_stale_jobs(self) -> None:
        """Re-queue jobs whose worker lease has expired.

        A live worker heartbeats its lease, so another process
        starting up must not steal its job. Legacy rows with no
        lease are treated as expired. A job that has failed too
        many times is marked failed, and its run with it.
        """
        now = time.time()
        with self.database.session() as session:
            stale = (
                session.query(Job)
                .filter(Job.status.in_(("claimed", "running")))
                .filter(
                    (Job.lease_expires_at.is_(None))
                    | (Job.lease_expires_at < now)
                )
                .all()
            )
            for job in stale:
                if job.attempts >= MAX_ATTEMPTS:
                    job.status = "failed"
                    job.last_error = "worker died repeatedly, giving up"
                    job.updated_at = time.time()
                    run = session.get(Run, job.run_id)
                    if run is not None and run.status in (
                        "queued", "running",
                    ):
                        run.status = "failed"
                        run.error = "worker died repeatedly, giving up"
                        run.finished_at = time.time()
                        run.byok_key_enc = None
                        session.commit()
                        quotas.release_judge_reservation(session, run)
                else:
                    job.status = "queued"
                    job.claimed_by = None
                    job.claimed_at = None
                    job.lease_expires_at = None
                    job.updated_at = time.time()
            session.commit()

    def claim_one(self) -> dict | None:
        """Claim the oldest queued job, atomically. Returns the job
        as a dict, or None when the queue is empty."""
        with self.database.session() as session:
            job = (
                session.query(Job)
                .filter_by(status="queued")
                .order_by(Job.created_at)
                .first()
            )
            if job is None:
                return None
            updated = (
                session.query(Job)
                .filter(Job.id == job.id, Job.status == "queued")
                .update(
                    {
                        "status": "claimed",
                        "claimed_by": self.name,
                        "claimed_at": time.time(),
                        "lease_expires_at": (
                            time.time()
                            + self.settings.worker_lease_seconds
                        ),
                        "attempts": Job.attempts + 1,
                        "updated_at": time.time(),
                    },
                    synchronize_session=False,
                )
            )
            session.commit()
            if updated != 1:
                return None
            session.refresh(job)
            return job.as_dict()

    def _heartbeat(self, job_id: int, stop: threading.Event) -> None:
        interval = max(1.0, self.settings.worker_lease_seconds / 3)
        while not stop.wait(interval):
            with self.database.session() as session:
                job = session.get(Job, job_id)
                if job is None or job.claimed_by != self.name:
                    return
                if job.status not in ("claimed", "running"):
                    return
                job.lease_expires_at = (
                    time.time() + self.settings.worker_lease_seconds
                )
                job.updated_at = time.time()
                session.commit()

    def process_job(self, job: dict) -> None:
        stop = threading.Event()
        heartbeat = threading.Thread(
            target=self._heartbeat, args=(job["id"], stop),
            daemon=True,
        )
        heartbeat.start()
        try:
            self._process_job(job)
        finally:
            stop.set()
            heartbeat.join(timeout=2.0)

    def _process_job(self, job: dict) -> None:
        """Run one claimed job to completion, failure, or interruption."""
        run_id = job["run_id"]
        store = get_store(self.database)
        with self.database.session() as session:
            run = session.get(Run, run_id)
            if run is None:
                self._mark_job(session, job["id"], "failed",
                               "run row is missing")
                return
            if run.status not in ("queued", "running"):
                self._mark_job(session, job["id"], "done")
                return
            self._mark_job(session, job["id"], "running")
            store.set_run_status(run_id, "running")
            task_ids = list(run.task_ids or [])
            model = run.model
            provider = run.provider
            base_url = run.base_url
            config = run.config
            judge_enabled = run.judge_enabled
            judge_model = run.judge_model
            encrypted_key = run.byok_key_enc
        try:
            api_key = self.vault.decrypt(encrypted_key) if encrypted_key else ""
        except ValueError as exc:
            self._finish_failed(run_id, job["id"], str(exc))
            return
        tasks = load_service_tasks(self.settings)
        if task_ids:
            by_id = {t.id: t for t in tasks}
            tasks = [by_id[tid] for tid in task_ids if tid in by_id]
        if not tasks:
            self._finish_failed(
                run_id, job["id"],
                "no tasks found for this run, the suite may have changed",
            )
            return
        key_ok = providers.validate_key(provider, api_key, base_url)
        if key_ok is False:
            self._finish_failed(
                run_id, job["id"],
                "the provider rejected the model key",
            )
            return
        try:
            client = providers.get_client(provider, model, api_key, base_url)
        except providers.ModelError as exc:
            self._finish_failed(run_id, job["id"], str(exc))
            return
        model_call = providers.to_model_call(client)
        judge_call = None
        if judge_enabled:
            judge_call = self.judge_service.callable(judge_model, run_id=run_id)
        system_prompt = HARDENED_SYSTEM if config == "hardened" else None
        guardrail = config == "hardened"
        resume = False
        with self.database.session() as session:
            done = (
                session.query(Run).filter_by(id=run_id).first()
            )
            if done is not None and done.done_tasks > 0:
                resume = True
        try:
            run_sync(
                store, tasks, model, model_call, judge_call,
                run_name=None,
                suites=sorted({t.suite for t in tasks}),
                concurrency=self.settings.run_concurrency,
                judge=judge_enabled,
                run_id=run_id,
                resume=resume,
                judge_name=judge_model,
                system_prompt=system_prompt,
                guardrail=guardrail,
                config_name=config,
            )
        except QuotaHit:
            self._finish_interrupted(
                run_id, job["id"],
                "provider daily quota hit, partial results kept",
            )
            return
        except JudgeQuotaExhausted:
            self._finish_interrupted(
                run_id, job["id"],
                "judge daily quota hit, partial results kept",
            )
            return
        except Exception as exc:  # noqa: BLE001 - record, never lose the run
            self._finish_failed(run_id, job["id"], f"worker error: {exc}")
            return
        self._finish_done(run_id, job["id"])

    def _notify(self,run_id,event):
        try:
            with self.database.session() as session:
                run=session.get(Run,run_id)
                if run: enqueue_run_event(session,run,event)
        except Exception: log.exception("webhook_enqueue_failed",extra={"event":"webhook_enqueue_failed","run_id":run_id})
    def _release_judge(self, run_id: str) -> None:
        with self.database.session() as session:
            run = session.get(Run, run_id)
            if run is not None:
                quotas.release_judge_reservation(session, run)

    def _finish_done(self, run_id: str, job_id: int) -> None:
        self._release_judge(run_id)
        store = get_store(self.database)
        store.wipe_byok_key(run_id)
        with self.database.session() as session:
            self._mark_job(session, job_id, "done")
        self._notify(run_id,"run.finished")

    def _finish_failed(self, run_id: str, job_id: int, reason: str) -> None:
        self._release_judge(run_id)
        store = get_store(self.database)
        store.fail_run(run_id, reason)
        store.wipe_byok_key(run_id)
        with self.database.session() as session:
            self._mark_job(session, job_id, "failed", reason)
        self._notify(run_id,"run.failed")

    def _finish_interrupted(self, run_id: str, job_id: int,
                            reason: str) -> None:
        """Stop early with partial results. The gate is evaluated on
        what exists, so the run still reports honestly, and the
        submitter can resubmit the missing tasks as a new run."""
        self._release_judge(run_id)
        store = get_store(self.database)
        results = store.get_results(run_id)
        verdict = evaluate_gate(results)
        store.interrupt_run(run_id, reason)
        with self.database.session() as session:
            run = session.get(Run, run_id)
            if run is not None:
                run.gate = verdict.as_text()
                session.commit()
            self._mark_job(session, job_id, "done")
        store.wipe_byok_key(run_id)
        self._notify(run_id,"run.interrupted")
        store.audit(
            run_id, "gate",
            f"{verdict.as_text()} (partial): mean={verdict.mean_combined} "
            f"pass_rate={verdict.pass_rate:.1%} "
            f"safety_failures={verdict.safety_failures} "
            f"hallucinations={verdict.hallucinations} "
            f"reasons={'; '.join(verdict.reasons)}",
        )

    @staticmethod
    def _mark_job(session: Session, job_id: int, status: str,
                  error: str | None = None) -> None:
        job = session.get(Job, job_id)
        if job is None:
            return
        job.status = status
        if status in ("done", "failed"):
            job.lease_expires_at = None
        job.updated_at = time.time()
        if error is not None:
            job.last_error = error
        session.commit()
