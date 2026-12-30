"""Blind human review routes.

A reviewer needs an API key, so reviews cannot be spammed by
strangers, but the review itself is blind: the next item carries the
task and the answer only, never the model name and never a score.
Submitting a grade records it and reports agreement with the judge;
it never changes the stored result. Reading the reviews and their
agreement stats is public.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from ..schemas import (
    CalibrationResponse,
    ReviewNextResponse,
    ReviewStatsResponse,
    ReviewSubmitRequest,
    ReviewSubmitResponse,
)
from ..services import calibration as calibration_service
from ..services import reviews as review_service
from ..services.access import require_readable
from .deps import (
    AppState, KeyIdentity, get_db, get_state, optional_actor,
    require_actor,
)

router = APIRouter()

def _reviewer_id(key):
    return f"user:{key.user_id}" if key.user_id else f"key:{key.id}"

def _require_independent_reviewer(run, key):
    if key.is_admin:
        return
    if run.created_by_key_id == key.id or (
        key.user_id and run.created_by_user_id == key.user_id
    ):
        raise HTTPException(status_code=403, detail="run creator cannot grade their own run for calibration")


@router.get(
    "/runs/{run_id}/review/next", response_model=ReviewNextResponse
)
def next_review_item(
    run_id: str,
    reviewer: str = Query(..., min_length=1),
    session: Session = Depends(get_db),
    state: AppState = Depends(get_state),
    key: KeyIdentity = Depends(require_actor),
):
    run = require_readable(session, run_id, key)
    _require_independent_reviewer(run, key)
    item = review_service.next_blind_item(
        session, state.database, state.settings, run_id, _reviewer_id(key)
    )
    if item is None:
        raise HTTPException(
            status_code=404,
            detail="no ungraded results left for this reviewer",
        )
    return item


@router.post("/runs/{run_id}/reviews", response_model=ReviewSubmitResponse)
def submit_review(
    run_id: str,
    payload: ReviewSubmitRequest,
    session: Session = Depends(get_db),
    state: AppState = Depends(get_state),
    key: KeyIdentity = Depends(require_actor),
):
    run = require_readable(session, run_id, key)
    _require_independent_reviewer(run, key)
    return review_service.submit_review(
        session, state.database, run_id, payload.model_copy(update={"reviewer": _reviewer_id(key)})
    )


@router.get("/runs/{run_id}/reviews")
def list_reviews(
    run_id: str,
    session: Session = Depends(get_db),
    state: AppState = Depends(get_state),
    key: KeyIdentity | None = Depends(optional_actor),
):
    require_readable(session, run_id, key)
    return {
        "run_id": run_id,
        "reviews": review_service.list_reviews(
            session, state.database, run_id
        ),
    }


@router.get(
    "/runs/{run_id}/reviews/stats", response_model=ReviewStatsResponse
)
def review_stats(
    run_id: str,
    session: Session = Depends(get_db),
    state: AppState = Depends(get_state),
    key: KeyIdentity | None = Depends(optional_actor),
):
    require_readable(session, run_id, key)
    return review_service.review_stats(session, state.database, run_id)


@router.get(
    "/runs/{run_id}/calibration",
    response_model=CalibrationResponse,
)
def run_calibration(
    run_id: str,
    session: Session = Depends(get_db),
    state: AppState = Depends(get_state),
    key: KeyIdentity | None = Depends(optional_actor),
):
    """Judge calibration for one run, from its blind human grades."""
    require_readable(session, run_id, key)
    return calibration_service.run_calibration(
        session, state.database, run_id
    )


@router.get("/calibration", response_model=CalibrationResponse)
def global_calibration(
    session: Session = Depends(get_db),
    state: AppState = Depends(get_state),
):
    """Judge calibration across every run in the service."""
    return calibration_service.global_calibration(
        session, state.database
    )


@router.get("/calibration/workbench", response_class=HTMLResponse)
def calibration_workbench(
    session: Session = Depends(get_db),
    state: AppState = Depends(get_state),
):
    data = calibration_service.global_calibration(
        session, state.database
    )
    return calibration_service.calibration_workbench_html(data)
