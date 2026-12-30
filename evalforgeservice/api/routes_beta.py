"""Controlled beta feedback, interest and operator summary.

Feedback is authenticated so every item has an owner we can reply to.
Interest is public but rate limited and never sends an invitation.
Nothing here stores prompts, model answers, passwords or API keys, and
obvious secret shaped text is rejected before storage.
"""
from __future__ import annotations

import re
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from ..dbmodels import BetaFeedback, BetaInterest, Result, Run, User
from ..services import accounts as acct
from .deps import KeyIdentity, get_db, require_actor, require_admin

router = APIRouter(tags=["beta"])
CATEGORIES = ("bug", "usability", "feature", "scoring", "performance", "other")
ROLES = ("ai_developer", "llm_researcher", "evaluation_professional",
         "ml_engineer", "ai_startup", "other")
SECRET_RE = re.compile(
    r"(efsvc_[A-Za-z0-9_-]{8,}|sk-[A-Za-z0-9_-]{16,}|"
    r"AIza[A-Za-z0-9_-]{20,}|Bearer\s+[A-Za-z0-9._-]{16,}|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----)", re.I)


def reject_secrets(value: str) -> str:
    if SECRET_RE.search(value or ""):
        raise ValueError(
            "remove API keys, passwords and secrets before sending")
    return value


class FeedbackIn(BaseModel):
    category: str
    message: str = Field(min_length=10, max_length=2000)
    page: str | None = Field(default=None, max_length=200)
    run_id: str | None = Field(default=None, max_length=12)
    rating: int | None = Field(default=None, ge=1, le=5)

    @field_validator("category")
    @classmethod
    def category_ok(cls, value):
        if value not in CATEGORIES:
            raise ValueError("category must be one of " + ", ".join(CATEGORIES))
        return value

    @field_validator("message", "page")
    @classmethod
    def no_secrets(cls, value):
        return reject_secrets(value) if value else value


class InterestIn(BaseModel):
    email: str = Field(max_length=320)
    name: str = Field(min_length=2, max_length=200)
    role: str
    organisation: str | None = Field(default=None, max_length=200)
    use_case: str = Field(min_length=20, max_length=1500)

    @field_validator("email")
    @classmethod
    def email_ok(cls, value):
        value = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("enter a valid email address")
        return value

    @field_validator("role")
    @classmethod
    def role_ok(cls, value):
        if value not in ROLES:
            raise ValueError("role must be one of " + ", ".join(ROLES))
        return value

    @field_validator("name", "organisation", "use_case")
    @classmethod
    def no_secrets(cls, value):
        return reject_secrets(value) if value else value


@router.post("/beta/feedback", status_code=201)
def submit_feedback(payload: FeedbackIn,
                    session: Session = Depends(get_db),
                    actor: KeyIdentity = Depends(require_actor)):
    bucket = f"beta-feedback:{actor.user_id or actor.id}"
    if not acct.rate_limit_auth(session, bucket, limit=20, window=86400):
        raise HTTPException(status_code=429,
                            detail="feedback limit reached for today")
    if payload.run_id:
        run = session.get(Run, payload.run_id)
        allowed = bool(run) and (
            actor.is_admin or run.created_by_key_id == actor.id
            or (actor.user_id and run.created_by_user_id == actor.user_id)
            or (actor.org_id and run.org_id == actor.org_id))
        if not allowed:
            raise HTTPException(status_code=404, detail="run not found")
    row = BetaFeedback(
        user_id=actor.user_id, org_id=actor.org_id,
        category=payload.category, message=payload.message.strip(),
        page=(payload.page or "").strip() or None,
        run_id=payload.run_id, rating=payload.rating,
        status="new", created_at=time.time())
    session.add(row)
    session.flush()
    acct.audit(session, "beta.feedback", actor.org_id, actor.user_id,
               run_id=payload.run_id, detail=payload.category)
    session.commit()
    return {"id": row.id, "status": row.status,
            "note": "Feedback received. Do not include secrets in follow ups."}


@router.post("/beta/interest", status_code=201)
def submit_interest(payload: InterestIn, request: Request,
                    session: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    if not acct.rate_limit_auth(session, f"beta-interest-ip:{ip}",
                                limit=5, window=86400):
        raise HTTPException(status_code=429,
                            detail="interest limit reached for today")
    existing = session.query(BetaInterest).filter_by(
        email=payload.email).first()
    if existing:
        return {"id": existing.id, "status": existing.status,
                "note": "Interest already recorded. Invitations are manual."}
    row = BetaInterest(
        email=payload.email, name=payload.name.strip(), role=payload.role,
        organisation=(payload.organisation or "").strip() or None,
        use_case=payload.use_case.strip(), status="new",
        created_at=time.time())
    session.add(row)
    session.flush()
    acct.audit(session, "beta.interest", None, None, detail=payload.role)
    session.commit()
    return {"id": row.id, "status": row.status,
            "note": "Interest recorded. Invitations are manual and limited."}


@router.get("/admin/beta/summary")
def beta_summary(session: Session = Depends(get_db),
                 key: KeyIdentity = Depends(require_admin)):
    """Operator view: counts and failure shape only, no run content."""
    since = time.time() - 7 * 86400
    run_counts = dict(session.query(Run.status, func.count(Run.id))
                      .filter(Run.created_at >= since)
                      .group_by(Run.status).all())
    feedback_counts = dict(
        session.query(BetaFeedback.category, func.count(BetaFeedback.id))
        .filter(BetaFeedback.created_at >= since)
        .group_by(BetaFeedback.category).all())
    result_total, result_errors, mean_latency = session.query(
        func.count(Result.run_id),
        func.sum(case((Result.error.is_(True), 1), else_=0)),
        func.avg(Result.latency_ms)).join(
            Run, Run.id == Result.run_id).filter(
                Run.created_at >= since).one()
    return {
        "window_days": 7,
        "users_total": session.query(func.count(User.id)).scalar() or 0,
        "runs_by_status": run_counts,
        "results_total": result_total or 0,
        "result_errors": int(result_errors or 0),
        "mean_latency_ms": round(float(mean_latency), 2) if mean_latency else None,
        "feedback_by_category": feedback_counts,
        "feedback_new": session.query(func.count(BetaFeedback.id)).filter_by(status="new").scalar() or 0,
        "interest_new": session.query(func.count(BetaInterest.id)).filter_by(status="new").scalar() or 0,
        "interest_total": session.query(func.count(BetaInterest.id)).scalar() or 0,
    }


@router.get("/admin/beta/feedback")
def beta_feedback(limit: int = Query(default=50, ge=1, le=200),
                  session: Session = Depends(get_db),
                  key: KeyIdentity = Depends(require_admin)):
    rows = (session.query(BetaFeedback)
            .order_by(BetaFeedback.id.desc()).limit(limit).all())
    return {"feedback": [r.as_dict() for r in rows]}


@router.get("/admin/beta/interest")
def beta_interest(limit: int = Query(default=50, ge=1, le=200),
                  session: Session = Depends(get_db),
                  key: KeyIdentity = Depends(require_admin)):
    rows = (session.query(BetaInterest)
            .order_by(BetaInterest.id.desc()).limit(limit).all())
    return {"interest": [r.as_dict() for r in rows]}
