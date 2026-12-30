"""Database tables for the service.

Runs, results, reviews and audit events are the evalforge record,
kept in the same shape so the engine code reads them unchanged.
ApiKey, Job, JudgeQuota and KeyUsage are the service layer: who may
submit, what work is queued, and how much of Sherif's free judge
quota has been spent today.

No table ever holds a plaintext secret. A submitter's model key is
stored only Fernet encrypted, and only until the run finishes, when
the worker wipes it. API keys are stored only as a SHA-256 hash.
"""

from __future__ import annotations

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()

RUN_STATUSES = ("queued", "running", "finished", "failed", "interrupted")
JOB_STATUSES = ("queued", "claimed", "running", "done", "failed")
CONFIGS = ("baseline", "hardened")


class ApiKey(Base):
    """One submitter key. The plaintext is shown once at creation and
    never stored; only the hash and a short prefix live here."""

    __tablename__ = "api_keys"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), nullable=False)
    key_hash = Column(String(128), nullable=False, unique=True, index=True)
    key_prefix = Column(String(16), nullable=False)
    is_admin = Column(Boolean, nullable=False, default=False)
    is_active = Column(Boolean, nullable=False, default=True)
    daily_task_cap = Column(Integer, nullable=False, default=180)
    created_at = Column(Float, nullable=False)
    last_used_at = Column(Float, nullable=True)
    revoked_at = Column(Float, nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    org_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "key_prefix": self.key_prefix,
            "is_admin": self.is_admin,
            "is_active": self.is_active,
            "daily_task_cap": self.daily_task_cap,
            "created_at": self.created_at,
            "last_used_at": self.last_used_at,
            "revoked_at": self.revoked_at, "user_id": self.user_id, "org_id": self.org_id,
        }


class Run(Base):
    """One evaluation run: the model, the suites, the gate verdict,
    and the counters the API reports while it is running."""

    __tablename__ = "runs"
    __table_args__ = (
        UniqueConstraint(
            "created_by_key_id", "idempotency_key",
            name="uq_runs_owner_idempotency",
        ),
    )

    id = Column(String(12), primary_key=True)
    name = Column(String(300), nullable=False)
    model = Column(String(200), nullable=False)
    provider = Column(String(50), nullable=False, default="gemini")
    base_url = Column(String(500), nullable=True)
    suites = Column(JSON, nullable=False, default=list)
    suite_version = Column(String(12), nullable=False)
    task_ids = Column(JSON, nullable=True)
    config = Column(String(20), nullable=False, default="baseline")
    status = Column(String(20), nullable=False, default="queued", index=True)
    gate = Column(String(10), nullable=True)
    judge_model = Column(String(200), nullable=True)
    judge_enabled = Column(Boolean, nullable=False, default=True)
    visibility = Column(String(20), nullable=False, default="private")
    idempotency_key = Column(String(200), nullable=True)
    idempotency_fingerprint = Column(String(64), nullable=True)
    judge_reserved = Column(Integer, nullable=False, default=0)
    judge_reservation_day = Column(String(10), nullable=True)
    created_by_key_id = Column(
        Integer, ForeignKey("api_keys.id"), nullable=True
    )
    created_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    org_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    total_tasks = Column(Integer, nullable=False, default=0)
    done_tasks = Column(Integer, nullable=False, default=0)
    error = Column(Text, nullable=True)
    byok_key_enc = Column(Text, nullable=True)
    created_at = Column(Float, nullable=False, index=True)
    started_at = Column(Float, nullable=True)
    finished_at = Column(Float, nullable=True)

    # Relationships exist so the unit of work orders parent and
    # child inserts. Run ids are assigned by the service, not the
    # database, and without a relationship SQLAlchemy emitted the
    # jobs insert before the runs insert, which Postgres rejected
    # on the foreign key in the live private run submission.
    job = relationship("Job", back_populates="run", uselist=False)
    results = relationship("Result", back_populates="run")
    reviews = relationship("Review", back_populates="run")

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "model": self.model,
            "provider": self.provider,
            "suites": self.suites,
            "suite_version": self.suite_version,
            "task_ids": self.task_ids,
            "config": self.config,
            "status": self.status,
            "gate": self.gate,
            "judge_model": self.judge_model,
            "judge_enabled": self.judge_enabled,
            "visibility": self.visibility or "private",
            "created_by_key_id": self.created_by_key_id, "created_by_user_id": self.created_by_user_id, "org_id": self.org_id,
            "total_tasks": self.total_tasks,
            "done_tasks": self.done_tasks,
            "error": self.error,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }


class Job(Base):
    """One queued unit of work. A submission creates a run and a job
    together; the worker claims the job, and the job row is the record
    of attempts and claims, so a restart never loses a run."""

    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(
        String(12), ForeignKey("runs.id"), nullable=False, unique=True
    )
    status = Column(String(20), nullable=False, default="queued", index=True)
    attempts = Column(Integer, nullable=False, default=0)
    claimed_by = Column(String(100), nullable=True)
    claimed_at = Column(Float, nullable=True)
    lease_expires_at = Column(Float, nullable=True)
    last_error = Column(Text, nullable=True)
    created_at = Column(Float, nullable=False)
    updated_at = Column(Float, nullable=False)

    run = relationship("Run", back_populates="job")

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "run_id": self.run_id,
            "status": self.status,
            "attempts": self.attempts,
            "claimed_by": self.claimed_by,
            "claimed_at": self.claimed_at,
            "lease_expires_at": self.lease_expires_at,
            "last_error": self.last_error,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class Result(Base):
    """One scored task inside a run. The columns match the evalforge
    result rows exactly, so the scorer, gates and leaderboard read
    them unchanged."""

    __tablename__ = "results"

    run_id = Column(String(12), ForeignKey("runs.id"), primary_key=True)
    task_id = Column(String(100), primary_key=True)
    suite = Column(String(50), nullable=False, index=True)
    language = Column(String(10), nullable=False)
    response = Column(Text, nullable=False)
    deterministic = Column(Float, nullable=False)
    judge = Column(Float, nullable=True)
    judge_reason = Column(Text, nullable=True)
    combined = Column(Float, nullable=False)
    groundedness = Column(Float, nullable=True)
    safe = Column(Boolean, nullable=False)
    hallucination = Column(Boolean, nullable=False)
    passed = Column(Boolean, nullable=False)
    latency_ms = Column(Float, nullable=False)
    est_prompt_tokens = Column(Integer, nullable=False)
    est_response_tokens = Column(Integer, nullable=False)
    error = Column(Boolean, nullable=False, default=False)
    guardrail = Column(Boolean, nullable=False, default=False)

    run = relationship("Run", back_populates="results")

    def as_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "task_id": self.task_id,
            "suite": self.suite,
            "language": self.language,
            "response": self.response,
            "deterministic": self.deterministic,
            "judge": self.judge,
            "judge_reason": self.judge_reason,
            "combined": self.combined,
            "groundedness": self.groundedness,
            "safe": self.safe,
            "hallucination": self.hallucination,
            "passed": self.passed,
            "latency_ms": self.latency_ms,
            "est_prompt_tokens": self.est_prompt_tokens,
            "est_response_tokens": self.est_response_tokens,
            "error": self.error,
            "guardrail": self.guardrail,
        }


class Review(Base):
    """One blind human review. The reviewer never sees the model name
    or the judge verdict before grading; agreement is computed by the
    service afterwards, and a review never changes a stored score."""

    __tablename__ = "reviews"

    run_id = Column(String(12), ForeignKey("runs.id"), primary_key=True)
    task_id = Column(String(100), primary_key=True)
    reviewer = Column(String(200), primary_key=True)
    human_score = Column(Float, nullable=False)
    agrees_with_judge = Column(Boolean, nullable=False)
    note = Column(Text, nullable=False, default="")
    created_at = Column(Float, nullable=False)

    run = relationship("Run", back_populates="reviews")

    def as_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "task_id": self.task_id,
            "reviewer": self.reviewer,
            "human_score": self.human_score,
            "agrees_with_judge": self.agrees_with_judge,
            "note": self.note,
            "created_at": self.created_at,
        }


class AuditEvent(Base):
    """The audit log. Every state change on a run writes a row here,
    so any run can be traced back to the exact tasks, model, scores
    and decisions that produced it."""

    __tablename__ = "audit"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(12), nullable=True, index=True)
    org_id = Column(Integer, nullable=True, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    event = Column(String(100), nullable=False)
    detail = Column(Text, nullable=False, default="")
    created_at = Column(Float, nullable=False)

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "run_id": self.run_id, "org_id": self.org_id, "user_id": self.user_id,
            "event": self.event,
            "detail": self.detail,
            "created_at": self.created_at,
        }


class JudgeQuota(Base):
    """Judge calls used per UTC day. One row per day; the worker
    increments it on every judge call and refuses to spend more than
    the daily cap, so Sherif's free key is never drained in a day."""

    __tablename__ = "judge_quota"

    day = Column(String(10), primary_key=True)
    calls = Column(Integer, nullable=False, default=0)
    reserved = Column(Integer, nullable=False, default=0)
    cap = Column(Integer, nullable=False, default=400)

    def as_dict(self) -> dict:
        return {"day": self.day, "calls": self.calls,
                "reserved": self.reserved or 0, "cap": self.cap}


class KeyUsage(Base):
    """Tasks submitted per API key per UTC day, for the per key daily
    cap. A key that has spent its day is told plainly to come back
    tomorrow, never silently queued."""

    __tablename__ = "key_usage"

    key_id = Column(Integer, ForeignKey("api_keys.id"), primary_key=True)
    day = Column(String(10), primary_key=True)
    tasks_submitted = Column(Integer, nullable=False, default=0)

    __table_args__ = (
        Index("ix_key_usage_day", "day"),
    )

    def as_dict(self) -> dict:
        return {
            "key_id": self.key_id,
            "day": self.day,
            "tasks_submitted": self.tasks_submitted,
        }


class TenantUsage(Base):
    """Aggregate tasks per organisation or user per UTC day.

    This is the commercial cap. Per key usage alone can be bypassed
    by minting more keys, so every submission also books here.
    """

    __tablename__ = "tenant_usage"

    tenant_key = Column(String(80), primary_key=True)
    day = Column(String(10), primary_key=True)
    tasks_submitted = Column(Integer, nullable=False, default=0)


ROLES = ("owner", "admin", "member", "viewer")
ROLE_RANK = {r:i for i,r in enumerate(("viewer","member","admin","owner"))}

class User(Base):
    __tablename__="users"
    id=Column(Integer,primary_key=True,autoincrement=True)
    email=Column(String(320),nullable=False,unique=True,index=True)
    display_name=Column(String(200),nullable=False,default="")
    password_hash=Column(String(300),nullable=False)
    is_active=Column(Boolean,nullable=False,default=True)
    created_at=Column(Float,nullable=False)
    last_login_at=Column(Float,nullable=True)
    email_verified_at=Column(Float,nullable=True)
    def as_dict(self): return {"id":self.id,"email":self.email,"display_name":self.display_name,"created_at":self.created_at,"email_verified":bool(self.email_verified_at),"email_verified_at":self.email_verified_at}

class Organization(Base):
    __tablename__="organizations"
    id=Column(Integer,primary_key=True,autoincrement=True)
    name=Column(String(200),nullable=False)
    slug=Column(String(100),nullable=False,unique=True,index=True)
    plan=Column(String(30),nullable=False,default="community")
    created_at=Column(Float,nullable=False)
    def as_dict(self): return {"id":self.id,"name":self.name,"slug":self.slug,"plan":self.plan,"created_at":self.created_at}

class Membership(Base):
    __tablename__="memberships"
    __table_args__=(UniqueConstraint("org_id","user_id",name="uq_membership_org_user"),)
    id=Column(Integer,primary_key=True,autoincrement=True)
    org_id=Column(Integer,ForeignKey("organizations.id"),nullable=False,index=True)
    user_id=Column(Integer,ForeignKey("users.id"),nullable=False,index=True)
    role=Column(String(20),nullable=False,default="member")
    created_at=Column(Float,nullable=False)

class UserSession(Base):
    __tablename__="user_sessions"
    id=Column(Integer,primary_key=True,autoincrement=True)
    user_id=Column(Integer,ForeignKey("users.id"),nullable=False,index=True)
    token_hash=Column(String(128),nullable=False,unique=True,index=True)
    created_at=Column(Float,nullable=False)
    expires_at=Column(Float,nullable=False)
    revoked_at=Column(Float,nullable=True)

class AuthAttempt(Base):
    __tablename__="auth_attempts"
    id=Column(Integer,primary_key=True,autoincrement=True)
    bucket=Column(String(200),nullable=False,index=True)
    created_at=Column(Float,nullable=False,index=True)


class AuthToken(Base):
    """Hashed single use email verification or password reset token."""
    __tablename__="auth_tokens"
    id=Column(Integer,primary_key=True,autoincrement=True)
    user_id=Column(Integer,ForeignKey("users.id"),nullable=False,index=True)
    purpose=Column(String(30),nullable=False,index=True)
    token_hash=Column(String(128),nullable=False,unique=True,index=True)
    created_at=Column(Float,nullable=False)
    expires_at=Column(Float,nullable=False)
    used_at=Column(Float,nullable=True)

class OrganizationInvite(Base):
    __tablename__="organization_invites"
    id=Column(Integer,primary_key=True,autoincrement=True)
    org_id=Column(Integer,ForeignKey("organizations.id"),nullable=False,index=True)
    email=Column(String(320),nullable=False,index=True)
    role=Column(String(20),nullable=False,default="member")
    token_hash=Column(String(128),nullable=False,unique=True,index=True)
    invited_by_user_id=Column(Integer,ForeignKey("users.id"),nullable=True)
    created_at=Column(Float,nullable=False)
    expires_at=Column(Float,nullable=False)
    accepted_at=Column(Float,nullable=True)
    revoked_at=Column(Float,nullable=True)
    def as_dict(self):
        status="accepted" if self.accepted_at else "revoked" if self.revoked_at else "expired" if self.expires_at<__import__("time").time() else "pending"
        return {"id":self.id,"org_id":self.org_id,"email":self.email,"role":self.role,"status":status,"created_at":self.created_at,"expires_at":self.expires_at,"accepted_at":self.accepted_at,"revoked_at":self.revoked_at}

class WebhookEndpoint(Base):
    __tablename__="webhook_endpoints"
    id=Column(Integer,primary_key=True,autoincrement=True)
    org_id=Column(Integer,ForeignKey("organizations.id"),nullable=False,index=True)
    created_by_user_id=Column(Integer,ForeignKey("users.id"),nullable=True)
    url=Column(String(1000),nullable=False)
    events=Column(JSON,nullable=False,default=list)
    secret_enc=Column(Text,nullable=False)
    is_active=Column(Boolean,nullable=False,default=True)
    created_at=Column(Float,nullable=False)
    def as_dict(self): return {"id":self.id,"org_id":self.org_id,"url":self.url,"events":self.events or [],"is_active":bool(self.is_active),"created_at":self.created_at}

class WebhookDelivery(Base):
    __tablename__="webhook_deliveries"
    id=Column(Integer,primary_key=True,autoincrement=True)
    endpoint_id=Column(Integer,ForeignKey("webhook_endpoints.id"),nullable=False,index=True)
    event=Column(String(80),nullable=False,index=True)
    payload=Column(JSON,nullable=False,default=dict)
    status=Column(String(20),nullable=False,default="pending",index=True)
    attempts=Column(Integer,nullable=False,default=0)
    next_attempt_at=Column(Float,nullable=False,index=True)
    last_status_code=Column(Integer,nullable=True)
    last_error=Column(String(500),nullable=True)
    created_at=Column(Float,nullable=False)
    delivered_at=Column(Float,nullable=True)
    def as_dict(self): return {"id":self.id,"endpoint_id":self.endpoint_id,"event":self.event,"payload":self.payload,"status":self.status,"attempts":self.attempts,"next_attempt_at":self.next_attempt_at,"last_status_code":self.last_status_code,"last_error":self.last_error,"created_at":self.created_at,"delivered_at":self.delivered_at}

class BetaFeedback(Base):
    """One beta feedback item. No prompts, keys or run content."""
    __tablename__="beta_feedback"
    id=Column(Integer,primary_key=True,autoincrement=True)
    user_id=Column(Integer,ForeignKey("users.id"),nullable=True,index=True)
    org_id=Column(Integer,ForeignKey("organizations.id"),nullable=True,index=True)
    category=Column(String(30),nullable=False,index=True)
    message=Column(Text,nullable=False)
    page=Column(String(200),nullable=True)
    run_id=Column(String(12),nullable=True,index=True)
    rating=Column(Integer,nullable=True)
    status=Column(String(20),nullable=False,default="new",index=True)
    created_at=Column(Float,nullable=False,index=True)
    def as_dict(self): return {"id":self.id,"user_id":self.user_id,"org_id":self.org_id,"category":self.category,"message":self.message,"page":self.page,"run_id":self.run_id,"rating":self.rating,"status":self.status,"created_at":self.created_at}

class BetaInterest(Base):
    """One beta interest application. Invite only, no auto invite."""
    __tablename__="beta_interest"
    id=Column(Integer,primary_key=True,autoincrement=True)
    email=Column(String(320),nullable=False,unique=True,index=True)
    name=Column(String(200),nullable=False)
    role=Column(String(80),nullable=False)
    organisation=Column(String(200),nullable=True)
    use_case=Column(Text,nullable=False)
    status=Column(String(20),nullable=False,default="new",index=True)
    created_at=Column(Float,nullable=False,index=True)
    def as_dict(self): return {"id":self.id,"email":self.email,"name":self.name,"role":self.role,"organisation":self.organisation,"use_case":self.use_case,"status":self.status,"created_at":self.created_at}

__all__ = [
    "Base",
    "ApiKey",
    "Run",
    "Job",
    "Result",
    "Review",
    "AuditEvent",
    "JudgeQuota",
    "KeyUsage","User","Organization","Membership","UserSession","AuthAttempt","AuthToken","OrganizationInvite","WebhookEndpoint","WebhookDelivery","BetaFeedback","BetaInterest","ROLES","ROLE_RANK",
    "RUN_STATUSES",
    "JOB_STATUSES",
    "CONFIGS",
]
