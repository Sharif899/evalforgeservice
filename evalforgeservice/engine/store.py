"""Storage: runs, results, human reviews, and the audit log.

This is the evalforge Store interface, backed by SQLAlchemy instead
of raw sqlite3, so the same tables serve SQLite by default and
Postgres through DATABASE_URL. The runner, gates and leaderboard
call the same method names and read the same dict shapes as before,
so the engine code runs unchanged.

Every method opens its own session, so the worker thread and the API
threads never share one. Writes commit at once, so a run that is
interrupted keeps everything it finished.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable

from sqlalchemy.orm import Session

from ..dbmodels import AuditEvent, Result, Review, Run


class Store:
    """The evalforge Store interface, on SQLAlchemy sessions."""

    def __init__(self, session_factory: Callable[[], Session]):
        self.session_factory = session_factory

    def audit(self, run_id: str, event: str, detail: str) -> None:
        with self.session_factory() as session:
            session.add(
                AuditEvent(
                    run_id=run_id, event=event, detail=detail,
                    created_at=time.time(),
                )
            )
            session.commit()

    def create_run(self, run_id: str, name: str, model: str,
                   suites: list[str], suite_version: str,
                   config: str = "baseline") -> None:
        with self.session_factory() as session:
            existing = session.get(Run, run_id)
            if existing is not None:
                return
            session.add(
                Run(
                    id=run_id, name=name, model=model,
                    suites=list(suites), suite_version=suite_version,
                    config=config, status="running", visibility="private",
                    created_at=time.time(),
                )
            )
            session.commit()
        self.audit(
            run_id, "run_started",
            f"model={model} suites={','.join(suites)} config={config}",
        )

    def save_result(self, run_id: str, task_id: str, suite: str,
                    language: str, response: str, score,
                    latency_ms: float, prompt_tokens: int,
                    response_tokens: int, error: bool = False,
                    guardrail: bool = False) -> None:
        with self.session_factory() as session:
            existing = session.get(Result, (run_id, task_id))
            session.merge(
                Result(
                    run_id=run_id, task_id=task_id, suite=suite,
                    language=language, response=response,
                    deterministic=score.deterministic, judge=score.judge,
                    judge_reason=getattr(score, "reason", None),
                    combined=score.combined,
                    groundedness=score.groundedness,
                    safe=score.safe,
                    hallucination=score.hallucination,
                    passed=score.passed, latency_ms=latency_ms,
                    est_prompt_tokens=prompt_tokens,
                    est_response_tokens=response_tokens,
                    error=error, guardrail=guardrail,
                )
            )
            if existing is None:
                # Atomic increment: two concurrent saves must each
                # add one, which a read-then-write count cannot do.
                session.query(Run).filter_by(id=run_id).update(
                    {"done_tasks": Run.done_tasks + 1},
                    synchronize_session=False,
                )
            session.commit()

    def finish_run(self, run_id: str, gate: str) -> None:
        with self.session_factory() as session:
            run = session.get(Run, run_id)
            if run is not None:
                run.status = "finished"
                run.gate = gate
                run.finished_at = time.time()
                # Final recount, so the counter is exact even if a
                # concurrent save raced the increment.
                run.done_tasks = (
                    session.query(Result)
                    .filter_by(run_id=run_id)
                    .count()
                )
                session.commit()
        self.audit(run_id, "run_finished", f"gate={gate}")

    def fail_run(self, run_id: str, reason: str) -> None:
        with self.session_factory() as session:
            run = session.get(Run, run_id)
            if run is not None:
                run.status = "failed"
                run.error = reason
                run.finished_at = time.time()
                session.commit()
        self.audit(run_id, "run_failed", reason)

    def interrupt_run(self, run_id: str, reason: str) -> None:
        """A run stopped early, for example on a provider daily quota
        hit. Partial results are kept, the gate is evaluated on what
        exists, and the run is marked interrupted, never failed, so
        the partial record stays honest."""
        with self.session_factory() as session:
            run = session.get(Run, run_id)
            if run is not None:
                run.status = "interrupted"
                run.error = reason
                run.finished_at = time.time()
                session.commit()
        self.audit(run_id, "run_interrupted", reason)

    def set_run_status(self, run_id: str, status: str,
                       error: str | None = None) -> None:
        with self.session_factory() as session:
            run = session.get(Run, run_id)
            if run is None:
                return
            run.status = status
            if status == "running" and run.started_at is None:
                run.started_at = time.time()
            if error is not None:
                run.error = error
            session.commit()

    def wipe_byok_key(self, run_id: str) -> None:
        """Remove the submitter's encrypted model key once the run is
        over. The key is never kept longer than the run that used it."""
        with self.session_factory() as session:
            run = session.get(Run, run_id)
            if run is not None and run.byok_key_enc is not None:
                run.byok_key_enc = None
                session.commit()

    def add_review(self, run_id: str, task_id: str, reviewer: str,
                   human_score: float, agrees_with_judge: bool,
                   note: str) -> None:
        with self.session_factory() as session:
            session.merge(
                Review(
                    run_id=run_id, task_id=task_id, reviewer=reviewer,
                    human_score=human_score,
                    agrees_with_judge=agrees_with_judge, note=note,
                    created_at=time.time(),
                )
            )
            session.commit()
        self.audit(
            run_id, "human_review",
            f"task={task_id} reviewer={reviewer} score={human_score}",
        )

    def get_run(self, run_id: str) -> dict | None:
        with self.session_factory() as session:
            run = session.get(Run, run_id)
            if run is None:
                return None
            return _run_dict(run)

    def list_runs(self) -> list[dict]:
        with self.session_factory() as session:
            rows = (
                session.query(Run)
                .order_by(Run.created_at.desc())
                .all()
            )
            return [_run_dict(r) for r in rows]

    def get_results(self, run_id: str) -> list[dict]:
        with self.session_factory() as session:
            rows = (
                session.query(Result)
                .filter_by(run_id=run_id)
                .order_by(Result.task_id)
                .all()
            )
            return [r.as_dict() for r in rows]

    def get_reviews(self, run_id: str) -> list[dict]:
        with self.session_factory() as session:
            rows = (
                session.query(Review)
                .filter_by(run_id=run_id)
                .order_by(Review.task_id)
                .all()
            )
            return [r.as_dict() for r in rows]

    def get_audit(self, run_id: str) -> list[dict]:
        with self.session_factory() as session:
            rows = (
                session.query(AuditEvent)
                .filter_by(run_id=run_id)
                .order_by(AuditEvent.id)
                .all()
            )
            return [r.as_dict() for r in rows]


def _run_dict(run: Run) -> dict:
    """The dict shape the engine reads: suites as a JSON string, the
    way the original sqlite3 store returned the raw row."""
    out = run.as_dict()
    out["suites"] = json.dumps(run.suites or [])
    return out
