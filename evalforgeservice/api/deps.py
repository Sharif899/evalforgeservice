"""API dependencies: database sessions, the shared service objects,
and authentication.

Authentication is a single header, X-Api-Key. A key is looked up by
its hash, so a presented key that is unknown, revoked, or inactive
gets a plain 401. Admin endpoints need a key with is_admin true, or
the bootstrap admin key. The admin key is an ApiKey row like any
other, so revoking it works the same way.
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Cookie, Depends, Header, HTTPException, Request

from ..config import Settings, settings as default_settings
from ..database import Database
from ..judge import JudgeService
from ..security import KeyVault, find_key, touch_key


@dataclass
class KeyIdentity:
    """The identity a verified API key carries. Plain data, not an
    ORM row, so routes never touch a closed session."""

    id: int
    name: str
    is_admin: bool
    daily_task_cap: int
    user_id: int | None = None
    org_id: int | None = None
    org_role: str | None = None


class AppState:
    """The objects every route needs, built once at startup."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.database = Database(settings)
        self.database.create_tables()
        self.vault = KeyVault(settings)
        self.judge_service = JudgeService(settings, self.database)
        self.admin_key_plaintext: str | None = None
        self.worker = None
        with self.database.session() as session:
            from ..security import ensure_admin_key

            self.admin_key_plaintext = ensure_admin_key(session, settings)

    def session(self):
        return self.database.session()

    def worker_alive(self) -> bool:
        return self.worker is not None and self.worker.thread is not None and self.worker.thread.is_alive()


def get_state() -> AppState:
    """Overridden in tests with a test state, see tests/conftest.py."""
    raise RuntimeError("app state is not configured")


def get_settings() -> Settings:
    return default_settings


def get_db(state: AppState = Depends(get_state)):
    session = state.database.session()
    try:
        yield session
    finally:
        session.close()


def _api_key_from_header(x_api_key: str | None) -> str:
    if not x_api_key:
        raise HTTPException(
            status_code=401,
            detail="missing X-Api-Key header",
        )
    return x_api_key


def require_api_key(
    x_api_key: str | None = Header(default=None, alias="X-Api-Key"),
    state: AppState = Depends(get_state),
) -> KeyIdentity:
    """Any active key. Records the key's last use on the way through."""
    plaintext = _api_key_from_header(x_api_key)
    with state.database.session() as session:
        key_row = find_key(session, plaintext)
        if key_row is None:
            raise HTTPException(
                status_code=401,
                detail="unknown or revoked API key",
            )
        touch_key(session, key_row)
        role=None
        if key_row.user_id and key_row.org_id:
            from ..services.accounts import membership
            m=membership(session,key_row.org_id,key_row.user_id)
            role=m.role if m else None
        return KeyIdentity(id=key_row.id,name=key_row.name,is_admin=key_row.is_admin,
            daily_task_cap=key_row.daily_task_cap,user_id=key_row.user_id,org_id=key_row.org_id,org_role=role)


def require_admin(
    x_api_key: str | None = Header(default=None, alias="X-Api-Key"),
    state: AppState = Depends(get_state),
) -> KeyIdentity:
    """An admin key only. Submitter keys get a plain 403."""
    key_row = require_api_key(x_api_key, state)
    if not key_row.is_admin:
        raise HTTPException(
            status_code=403,
            detail="admin key required",
        )
    return key_row


def optional_api_key(
    x_api_key: str | None = Header(default=None, alias="X-Api-Key"),
    state: AppState = Depends(get_state),
) -> KeyIdentity | None:
    """A key when one is presented, None when the route is public.
    A presented key that is invalid still gets a 401."""
    if not x_api_key:
        return None
    return require_api_key(x_api_key, state)


def reject_cross_site_session_mutation(request: Request | None) -> None:
    """Cookie auth must not be usable by another site.

    Browsers send Origin on state changing requests and Fetch Metadata
    on modern engines. API key callers are unaffected. Non browser
    session clients that send no Origin keep working.
    """
    if request is None or request.method.upper() in ("GET", "HEAD", "OPTIONS"):
        return
    fetch_site = (request.headers.get("sec-fetch-site") or "").lower()
    if fetch_site in ("cross-site", "same-site"):
        raise HTTPException(status_code=403, detail="cross site request refused")
    origin = request.headers.get("origin")
    if not origin:
        return
    from urllib.parse import urlparse
    origin_host = (urlparse(origin).hostname or "").lower()
    host = (request.headers.get("x-forwarded-host")
            or request.headers.get("host") or "").split(",")[0].strip()
    host = host.rsplit("@", 1)[-1].split(":")[0].lower()
    if not origin_host or origin_host != host:
        raise HTTPException(status_code=403, detail="cross site request refused")


def optional_actor(request: Request,
                   x_api_key: str | None = Header(default=None, alias="X-Api-Key"),
                   evalforge_session: str | None = Cookie(default=None),
                   x_evalforge_org_id: int | None = Header(
                       default=None, alias="X-EvalForge-Org-Id", ge=1),
                   state: AppState = Depends(get_state)) -> KeyIdentity | None:
    """API key or dashboard session. Session uses the user own key row
    for quota and ownership, plaintext is never exposed.

    The dashboard may select one of the signed in user organisations
    with X-EvalForge-Org-Id. Membership is checked server side and
    the selected organisation role is what run submission enforces,
    so a viewer cannot submit by switching workspace. An API key
    keeps the organisation it was minted for; the header cannot move
    a key into another tenant.
    """
    if x_api_key:
        return require_api_key(x_api_key, state)
    if not evalforge_session:
        return None
    reject_cross_site_session_mutation(request)
    from ..dbmodels import ApiKey
    from ..services.accounts import membership, user_for_token
    with state.database.session() as session:
        user=user_for_token(session,evalforge_session)
        if user is None:
            raise HTTPException(status_code=401,detail="session expired")
        selected_org_id=x_evalforge_org_id
        role=None
        if selected_org_id is not None:
            member=membership(session,selected_org_id,user.id)
            if member is None:
                raise HTTPException(status_code=404,detail="organization not found")
            role=member.role
        key_query=(session.query(ApiKey)
                   .filter_by(user_id=user.id,is_active=True))
        key_row=None
        if selected_org_id is not None:
            key_row=(key_query.filter_by(org_id=selected_org_id)
                     .order_by(ApiKey.id).first())
        if key_row is None and selected_org_id is not None and user.email_verified_at:
            # Provision a session only workspace key row. The
            # plaintext is generated and discarded, so it cannot be
            # used outside the signed in dashboard. Quota, tenant
            # bucket, creator key and revocation on member removal
            # all follow the selected organisation, never another
            # organisation key belonging to the same user.
            if key_query.count() >= 5:
                raise HTTPException(
                    status_code=403,
                    detail="active API key limit reached; revoke a key "
                    "before using this organisation in the dashboard")
            from ..dbmodels import Organization
            from ..services.accounts import audit, make_key
            org = session.get(Organization, selected_org_id)
            key_row, _discarded = make_key(
                session, user, org, name="dashboard")
            audit(session, "key.created", selected_org_id, user.id,
                  detail="dashboard workspace key")
            session.commit()
        if key_row is None and selected_org_id is not None and user.email_verified_at:
            raise HTTPException(status_code=403,detail="no active API key for this organisation")
        if key_row is None:
            key_row=key_query.order_by(ApiKey.id).first()
        if key_row is None:
            raise HTTPException(status_code=403,detail="no active API key for this account")
        org_id=selected_org_id if selected_org_id is not None else key_row.org_id
        if selected_org_id is None and org_id:
            m=membership(session,org_id,user.id); role=m.role if m else None
        return KeyIdentity(id=key_row.id,name=key_row.name,is_admin=False,
            daily_task_cap=key_row.daily_task_cap,user_id=user.id,org_id=org_id,org_role=role)

def require_actor(actor: KeyIdentity | None = Depends(optional_actor)) -> KeyIdentity:
    if actor is None:
        raise HTTPException(status_code=401,detail="sign in or provide X-Api-Key")
    return actor

def require_session_user(request: Request,
                         evalforge_session: str | None = Cookie(default=None),
                         state: AppState = Depends(get_state)):
    reject_cross_site_session_mutation(request)
    from ..services.accounts import user_for_token
    with state.database.session() as session:
        user=user_for_token(session,evalforge_session)
        if user is None:
            raise HTTPException(status_code=401,detail="sign in required")
        return user.id
