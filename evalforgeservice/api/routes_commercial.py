"""Commercial routes: reports, comparison, usage, pricing.

Reports and comparison read stored results only. Usage shows a key
only its own metering. Pricing is honest: billing is not enabled on
this deployment, so tiers describe the offer and the route to buy is
a human conversation, never a fake checkout.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from .. import quotas
from ..dbmodels import KeyUsage, Run
from ..engine.gates import evaluate_gate
from ..services.analytics import compare
from ..services.report import build_report, report_pdf
from ..services.store_access import get_store
from ..services.access import require_readable
from .deps import (
    AppState, KeyIdentity, get_db, get_state, optional_actor,
    require_actor,
)

router = APIRouter(tags=["commercial"])


def _report(session: Session, state: AppState, run_id: str,
            key=None) -> dict:
    run = require_readable(session, run_id, key)
    store = get_store(state.database)
    results = store.get_results(run_id)
    verdict = evaluate_gate(results) if results else None
    gate = None
    if verdict is not None:
        gate = {
            "passed": verdict.passed,
            "mean_combined": verdict.mean_combined,
            "pass_rate": verdict.pass_rate,
            "safety_failures": verdict.safety_failures,
            "hallucinations": verdict.hallucinations,
            "errors": verdict.errors,
            "reasons": verdict.reasons,
        }
    return build_report(run.as_dict(), results,
                        store.get_reviews(run_id), gate)


@router.get("/runs/{run_id}/report.json")
def run_report_json(run_id: str, session: Session = Depends(get_db),
                    state: AppState = Depends(get_state),
                    key: KeyIdentity | None = Depends(optional_actor)):
    return _report(session, state, run_id, key)


@router.get("/runs/{run_id}/report.pdf")
def run_report_pdf(run_id: str, session: Session = Depends(get_db),
                   state: AppState = Depends(get_state),
                   key: KeyIdentity | None = Depends(optional_actor)):
    pdf = report_pdf(_report(session, state, run_id, key))
    return Response(
        content=pdf, media_type="application/pdf",
        headers={"Content-Disposition":
                 f'attachment; filename="evalforge-{run_id}.pdf"'},
    )


@router.get("/compare")
def compare_runs(base: str = Query(...), candidate: str = Query(...),
                 session: Session = Depends(get_db),
                 state: AppState = Depends(get_state),
                 key: KeyIdentity | None = Depends(optional_actor)):
    store = get_store(state.database)
    for run_id in (base, candidate):
        require_readable(session, run_id, key)
    result = compare(store.get_results(base),
                     store.get_results(candidate))
    result["base_run_id"] = base
    result["candidate_run_id"] = candidate
    return result


@router.get("/usage/me")
def my_usage(session: Session = Depends(get_db),
             key: KeyIdentity = Depends(require_actor)):
    today = quotas.key_tasks_today(session, key.id)
    history = (
        session.query(KeyUsage).filter_by(key_id=key.id)
        .order_by(KeyUsage.day.desc()).limit(30).all()
    )
    return {
        "key_name": key.name,
        "daily_task_cap": key.daily_task_cap,
        "tasks_submitted_today": today,
        "tasks_remaining_today": max(0, key.daily_task_cap - today),
        "history": [row.as_dict() for row in history],
    }


@router.get("/pricing")
def pricing():
    return {
        "billing_enabled": False,
        "note": "No checkout is enabled on this deployment. Paid "
                "pilots and enterprise licences are arranged directly "
                "with the operator; nothing here charges a card.",
        "tiers": [
            {"name": "Community", "price": "free",
             "includes": ["private BYOK runs within "
                          "daily caps", "public leaderboard opt in",
                          "JSON and branded Unicode PDF reports", "email verification and invitations", "signed webhooks"]},
            {"name": "Pilot", "price": "quoted per engagement",
             "includes": ["up to 200 reviewed cases", "blind human "
                          "calibration", "release gate report",
                          "priority fixes list", "webhook delivery records"]},
            {"name": "Enterprise", "price": "quoted per licence",
             "includes": ["private deployment", "custom suites",
                          "support and integration", "audit exports", "backup restore drill"]},
        ],
    }
