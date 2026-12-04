"""Run routes: submit an evaluation, follow its status, read its
results, cancel it before it starts.

Submission needs an API key. Reading a run is public: the run, its
scores and its gate verdict are the public record. Cancelling needs
the key that submitted the run, or an admin key. The submitter's
model key never appears in any response.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..schemas import (
    ResultItem,
    RunDetailResponse,
    RunStatusResponse,
    RunSubmitRequest,
    RunSubmitResponse,
)
from ..services import runs as run_service
from .deps import (
    AppState,
    KeyIdentity,
    get_db,
    get_state,
    require_api_key,
)

router = APIRouter()


@router.post("/runs", response_model=RunSubmitResponse, status_code=202)
def submit_run(
    payload: RunSubmitRequest,
    session: Session = Depends(get_db),
    state: AppState = Depends(get_state),
    key: KeyIdentity = Depends(require_api_key),
):
    return run_service.submit_run(
        session, state.settings, state.database, state.vault,
        state.judge_service, key, payload,
    )


@router.get("/runs")
def list_runs(
    status: str | None = Query(default=None),
    model: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_db),
):
    rows, total = run_service.list_runs(
        session, status=status, model=model, limit=limit, offset=offset
    )
    return {"runs": rows, "total": total, "limit": limit, "offset": offset}


@router.get("/runs/{run_id}", response_model=RunDetailResponse)
def get_run(
    run_id: str,
    session: Session = Depends(get_db),
    state: AppState = Depends(get_state),
):
    detail = run_service.get_run_detail(
        session, state.database, state.settings, run_id
    )
    if detail is None:
        raise HTTPException(status_code=404, detail="run not found")
    return detail


@router.get("/runs/{run_id}/results")
def get_results(
    run_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_db),
    state: AppState = Depends(get_state),
):
    from ..services.store_access import get_store

    store = get_store(state.database)
    if store.get_run(run_id) is None:
        raise HTTPException(status_code=404, detail="run not found")
    results = store.get_results(run_id)
    total = len(results)
    page = results[offset:offset + limit]
    return {
        "run_id": run_id,
        "results": [ResultItem(**r) for r in page],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/runs/{run_id}/status", response_model=RunStatusResponse)
def get_status(
    run_id: str,
    session: Session = Depends(get_db),
):
    status = run_service.get_run_status(session, run_id)
    if status is None:
        raise HTTPException(status_code=404, detail="run not found")
    return status


@router.post("/runs/{run_id}/cancel", response_model=RunStatusResponse)
def cancel_run(
    run_id: str,
    session: Session = Depends(get_db),
    state: AppState = Depends(get_state),
    key: KeyIdentity = Depends(require_api_key),
):
    from ..dbmodels import Run

    run = session.get(Run, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    if run.created_by_key_id != key.id and not key.is_admin:
        raise HTTPException(
            status_code=403,
            detail="only the key that submitted this run, or an admin, "
            "can cancel it",
        )
    cancelled = run_service.cancel_run(session, state.database, run_id)
    if cancelled is None:
        raise HTTPException(status_code=404, detail="run not found")
    return cancelled
