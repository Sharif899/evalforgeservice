"""Admin routes: keys, quota, gate history, jobs, audit, stats.

Admin only. Issuing a key returns the plaintext once; revoking one
never deletes it, so the audit trail keeps the key's history. The
quota page shows the judge spend for today, the gate history shows
every finished run's verdict, and the stats page is the whole
service at a glance.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..schemas import (
    AdminStatsResponse,
    ApiKeyCreateRequest,
    ApiKeyCreatedResponse,
    ApiKeyResponse,
    GateHistoryItem,
    QuotaResponse,
)
from ..services import admin as admin_service
from .deps import (
    AppState,
    KeyIdentity,
    get_db,
    get_state,
    require_admin,
)

router = APIRouter()


@router.post(
    "/admin/keys", response_model=ApiKeyCreatedResponse, status_code=201
)
def create_key(
    payload: ApiKeyCreateRequest,
    session: Session = Depends(get_db),
    state: AppState = Depends(get_state),
    key: KeyIdentity = Depends(require_admin),
):
    return admin_service.create_key(session, state.settings, payload)


@router.get("/admin/keys")
def list_keys(
    session: Session = Depends(get_db),
    key: KeyIdentity = Depends(require_admin),
):
    return {"keys": admin_service.list_keys(session)}


@router.delete("/admin/keys/{key_id}", response_model=ApiKeyResponse)
def revoke_key(
    key_id: int,
    session: Session = Depends(get_db),
    key: KeyIdentity = Depends(require_admin),
):
    return admin_service.revoke_key(session, key_id)


@router.get("/admin/quota", response_model=QuotaResponse)
def quota(
    session: Session = Depends(get_db),
    state: AppState = Depends(get_state),
    key: KeyIdentity = Depends(require_admin),
):
    return admin_service.quota_state(
        session, state.settings, state.judge_service
    )


@router.get("/admin/gates")
def gates(
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_db),
    state: AppState = Depends(get_state),
    key: KeyIdentity = Depends(require_admin),
):
    rows = admin_service.gate_history(session, state.database, limit)
    return {"gates": rows}


@router.get("/admin/stats", response_model=AdminStatsResponse)
def stats(
    session: Session = Depends(get_db),
    state: AppState = Depends(get_state),
    key: KeyIdentity = Depends(require_admin),
):
    return admin_service.admin_stats(
        session, state.settings, state.judge_service
    )


@router.get("/admin/jobs")
def jobs(
    status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_db),
    key: KeyIdentity = Depends(require_admin),
):
    return {"jobs": admin_service.list_jobs(session, status, limit)}


@router.get("/admin/audit")
def audit_recent(
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_db),
    key: KeyIdentity = Depends(require_admin),
):
    return {"audit": admin_service.audit_recent(session, limit)}


@router.get("/admin/audit/{run_id}")
def audit_run(
    run_id: str,
    session: Session = Depends(get_db),
    key: KeyIdentity = Depends(require_admin),
):
    return {
        "run_id": run_id,
        "audit": admin_service.audit_for_run(session, run_id),
    }
