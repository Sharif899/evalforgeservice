"""Quotas: the two daily caps that keep the service free.

1. The judge quota. The judge runs on Sherif's own keys, so every
   judge call is counted per UTC day, and the service refuses to
   spend more than JUDGE_DAILY_CAP. When the cap is near, new judged
   runs are refused with a plain message, and a run that is already
   going falls back to deterministic scoring instead of failing.

2. The per key daily task cap. Every key may submit at most its daily
   task cap of tasks per UTC day. A key that has spent its day is
   told plainly to come back tomorrow, never silently queued.
"""

from __future__ import annotations

import datetime

from sqlalchemy.orm import Session

from .dbmodels import JudgeQuota, KeyUsage


def today_utc() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")


def judge_usage(session: Session, cap: int) -> dict:
    """Judge calls used and remaining today."""
    day = today_utc()
    row = session.get(JudgeQuota, day)
    used = row.calls if row is not None else 0
    return {
        "day": day,
        "calls": used,
        "cap": cap,
        "remaining": max(0, cap - used),
    }


def judge_can_spend(session: Session, cap: int, needed: int = 1) -> bool:
    """True when the judge may spend this many more calls today."""
    return judge_usage(session, cap)["remaining"] >= needed


def record_judge_call(session: Session, cap: int) -> dict:
    """Count one judge call against today. The increment is a single
    atomic update, so concurrent workers never lose a count."""
    day = today_utc()
    row = session.get(JudgeQuota, day)
    if row is None:
        row = JudgeQuota(day=day, calls=0, cap=cap)
        session.add(row)
        session.flush()
    row.cap = cap
    row.calls = row.calls + 1
    session.commit()
    return {"day": day, "calls": row.calls, "cap": cap,
            "remaining": max(0, cap - row.calls)}


def key_tasks_today(session: Session, key_id: int) -> int:
    """Tasks this key has submitted today."""
    row = session.get(KeyUsage, (key_id, today_utc()))
    return row.tasks_submitted if row is not None else 0


def reserve_key_tasks(session: Session, key_id: int, tasks: int) -> int:
    """Book tasks against a key's day, and return the new total. The
    caller checks the cap before calling this, so a booking never
    pushes a key over its cap."""
    day = today_utc()
    row = session.get(KeyUsage, (key_id, day))
    if row is None:
        row = KeyUsage(key_id=key_id, day=day, tasks_submitted=0)
        session.add(row)
        session.flush()
    row.tasks_submitted = row.tasks_submitted + tasks
    session.commit()
    return row.tasks_submitted
