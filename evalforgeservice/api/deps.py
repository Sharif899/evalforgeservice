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

from fastapi import Depends, Header, HTTPException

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
        return KeyIdentity(
            id=key_row.id,
            name=key_row.name,
            is_admin=key_row.is_admin,
            daily_task_cap=key_row.daily_task_cap,
        )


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
