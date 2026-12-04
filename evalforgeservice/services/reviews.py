"""Blind human review: reviewers grade answers without knowing which
model wrote them and without seeing the judge verdict first.

A review never changes a stored score. It is recorded alongside the
run, and agreement with the judge is computed afterwards, so the
review measures the judge instead of editing history. The next item
for a reviewer is picked at random from the results they have not
graded yet, and the payload carries the task and the answer only:
no model name, no deterministic score, no judge score.
"""

from __future__ import annotations

import random
import time

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..config import Settings
from ..database import Database
from ..dbmodels import Review
from ..engine.tasks import Task
from ..schemas import (
    ReviewNextResponse,
    ReviewStatsResponse,
    ReviewSubmitRequest,
    ReviewSubmitResponse,
)
from ..taskstore import task_by_id
from .store_access import get_store


def _reviewed_task_ids(session: Session, run_id: str,
                       reviewer: str) -> set[str]:
    rows = (
        session.query(Review)
        .filter_by(run_id=run_id, reviewer=reviewer)
        .all()
    )
    return {r.task_id for r in rows}


def next_blind_item(session: Session, database: Database,
                    settings: Settings, run_id: str,
                    reviewer: str) -> ReviewNextResponse | None:
    """The next ungraded result for this reviewer, blind. Returns
    None when the run has no results yet, or the reviewer has graded
    every result in it."""
    store = get_store(database)
    run = store.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    if run["status"] not in ("finished", "interrupted"):
        raise HTTPException(
            status_code=409,
            detail=f"reviews open when a run is finished, this run is "
            f"{run['status']}",
        )
    results = store.get_results(run_id)
    if not results:
        return None
    done = _reviewed_task_ids(session, run_id, reviewer)
    open_results = [r for r in results if r["task_id"] not in done]
    if not open_results:
        return None
    picked = random.choice(open_results)
    task = task_by_id(settings, picked["task_id"])
    if task is None:
        raise HTTPException(
            status_code=500,
            detail="reviewed task is not in the loaded suites",
        )
    return ReviewNextResponse(
        run_id=run_id,
        task_id=picked["task_id"],
        suite=picked["suite"],
        language=picked["language"],
        prompt=task.prompt,
        reference=task.reference,
        response=picked["response"],
        remaining=len(open_results) - 1,
    )


def submit_review(session: Session, database: Database,
                  run_id: str, payload: ReviewSubmitRequest
                  ) -> ReviewSubmitResponse:
    """Record a blind grade. Agreement is judged against the stored
    judge score: within 1.0 counts as agreement, the same rule
    evalforge uses. A review never changes the stored result."""
    store = get_store(database)
    run = store.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    results = {r["task_id"]: r for r in store.get_results(run_id)}
    result = results.get(payload.task_id)
    if result is None:
        raise HTTPException(
            status_code=404, detail="task result not found in this run"
        )
    judge_score = result.get("judge")
    agrees = judge_score is not None and abs(
        payload.human_score - judge_score
    ) <= 1.0
    store.add_review(
        run_id, payload.task_id, payload.reviewer,
        payload.human_score, agrees, payload.note,
    )
    return ReviewSubmitResponse(
        run_id=run_id,
        task_id=payload.task_id,
        reviewer=payload.reviewer,
        human_score=payload.human_score,
        agrees_with_judge=agrees,
        judge_score=judge_score,
    )


def list_reviews(session: Session, database: Database,
                 run_id: str) -> list[dict]:
    store = get_store(database)
    if store.get_run(run_id) is None:
        raise HTTPException(status_code=404, detail="run not found")
    return store.get_reviews(run_id)


def review_stats(session: Session, database: Database,
                 run_id: str) -> ReviewStatsResponse:
    store = get_store(database)
    run = store.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    reviews = store.get_reviews(run_id)
    results = store.get_results(run_id)
    reviewers = {r["reviewer"] for r in reviews}
    if reviews:
        agreement = round(
            sum(1 for r in reviews if r["agrees_with_judge"])
            / len(reviews), 3
        )
        mean_human = round(
            sum(r["human_score"] for r in reviews) / len(reviews), 2
        )
    else:
        agreement = None
        mean_human = None
    return ReviewStatsResponse(
        run_id=run_id,
        reviewed_tasks=len({r["task_id"] for r in reviews}),
        total_tasks=len(results),
        reviewers=len(reviewers),
        agreement_rate=agreement,
        mean_human_score=mean_human,
    )


def task_for_review(settings: Settings, task_id: str) -> Task | None:
    return task_by_id(settings, task_id)
