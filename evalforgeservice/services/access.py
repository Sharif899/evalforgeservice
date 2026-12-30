"""Owner scoped run access.

A run is private by default. Only an explicit public opt in at
submission, the submitting key, or an admin key may read it. Callers
turn a denied private run into a 404, so existence is not leaked.
"""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..dbmodels import Run


def can_read(run: Run | dict | None, key) -> bool:
    if run is None:
        return False
    visibility = (
        run.get("visibility") if isinstance(run, dict)
        else getattr(run, "visibility", None)
    ) or "private"
    if visibility == "public":
        return True
    if key is None:
        return False
    if getattr(key, "is_admin", False):
        return True
    owner = (
        run.get("created_by_key_id") if isinstance(run, dict)
        else getattr(run, "created_by_key_id", None)
    )
    return owner is not None and owner == getattr(key, "id", None)


def require_readable(session: Session, run_id: str, key) -> Run:
    run = session.get(Run, run_id)
    if run is None or not can_read(run, key):
        raise HTTPException(status_code=404, detail="run not found")
    return run
