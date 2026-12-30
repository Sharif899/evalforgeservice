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

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .dbmodels import JudgeQuota, KeyUsage, Run, TenantUsage


def today_utc() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")


def judge_usage(session: Session, cap: int) -> dict:
    """Judge calls used and remaining today."""
    day = today_utc()
    row = session.get(JudgeQuota, day)
    used = row.calls if row is not None else 0
    reserved = (row.reserved or 0) if row is not None else 0
    return {
        "day": day,
        "calls": used,
        "reserved": reserved,
        "cap": cap,
        "remaining": max(0, cap - used - reserved),
    }


def judge_can_spend(session: Session, cap: int, needed: int = 1) -> bool:
    """True when the judge may spend this many more calls today."""
    return judge_usage(session, cap)["remaining"] >= needed


def _insert_if_missing(session: Session, row) -> None:
    """Insert a quota row inside a savepoint.

    A concurrent creator can win the race. The savepoint rolls back
    only this insert, never reservations already made in the caller's
    transaction, on SQLite and Postgres alike.
    """
    try:
        with session.begin_nested():
            session.add(row)
            session.flush()
    except IntegrityError:
        pass


def _ensure_judge_row(session: Session, day: str, cap: int) -> None:
    if session.get(JudgeQuota, day) is None:
        _insert_if_missing(session, JudgeQuota(day=day, calls=0, cap=cap))


def reserve_judge_call(session: Session, cap: int) -> bool:
    """Reserve one judge call against today, atomically.

    The conditional UPDATE is the cap: it only increments while the
    count is below the cap, so concurrent callers can never push the
    day past it, in this process or any other. Reserving before the
    provider call means a failed call still counts, which is the
    conservative direction for a cap that protects free quota.
    Returns False when the cap is spent.
    """
    day = today_utc()
    _ensure_judge_row(session, day, cap)
    result = session.execute(
        update(JudgeQuota)
        .where(
            JudgeQuota.day == day,
            JudgeQuota.calls + JudgeQuota.reserved < cap,
        )
        .values(calls=JudgeQuota.calls + 1, cap=cap)
    )
    session.commit()
    return result.rowcount == 1


def record_judge_call(session: Session, cap: int) -> dict:
    """Count one judge call against today with an atomic increment,
    so concurrent workers never lose a count."""
    day = today_utc()
    _ensure_judge_row(session, day, cap)
    session.execute(
        update(JudgeQuota)
        .where(JudgeQuota.day == day)
        .values(calls=JudgeQuota.calls + 1, cap=cap)
    )
    session.commit()
    return judge_usage(session, cap)


def key_tasks_today(session: Session, key_id: int) -> int:
    """Tasks this key has submitted today."""
    row = session.get(KeyUsage, (key_id, today_utc()))
    return row.tasks_submitted if row is not None else 0


def reserve_key_tasks(session: Session, key_id: int, tasks: int) -> int:
    """Book tasks against a key's day with an atomic increment, and
    return the new total."""
    day = today_utc()
    _ensure_key_usage_row(session, key_id, day)
    session.execute(
        update(KeyUsage)
        .where(KeyUsage.key_id == key_id, KeyUsage.day == day)
        .values(tasks_submitted=KeyUsage.tasks_submitted + tasks)
    )
    session.commit()
    return key_tasks_today(session, key_id)


def _ensure_key_usage_row(session: Session, key_id: int,
                          day: str) -> None:
    if session.get(KeyUsage, (key_id, day)) is None:
        _insert_if_missing(
            session,
            KeyUsage(key_id=key_id, day=day, tasks_submitted=0),
        )


def reserve_key_tasks_capped(session: Session, key_id: int, tasks: int,
                             cap: int, *, commit: bool = True) -> bool:
    """Book tasks only if they fit under the key's daily cap.

    The conditional UPDATE is the enforcement: concurrent submissions
    for one key cannot collectively pass a check and then overshoot,
    because only the update that still fits increments. Returns
    False, booking nothing, when the run does not fit.
    """
    day = today_utc()
    _ensure_key_usage_row(session, key_id, day)
    result = session.execute(
        update(KeyUsage)
        .where(
            KeyUsage.key_id == key_id,
            KeyUsage.day == day,
            KeyUsage.tasks_submitted + tasks <= cap,
        )
        .values(tasks_submitted=KeyUsage.tasks_submitted + tasks)
    )
    if commit:
        session.commit()
    else:
        session.flush()
    return result.rowcount == 1


def release_key_tasks(session: Session, key_id: int, tasks: int,
                      *, commit: bool = True) -> None:
    """Refund tasks booked against a key, never below zero."""
    if tasks <= 0:
        return
    session.execute(
        update(KeyUsage)
        .where(
            KeyUsage.key_id == key_id,
            KeyUsage.day == today_utc(),
            KeyUsage.tasks_submitted >= tasks,
        )
        .values(tasks_submitted=KeyUsage.tasks_submitted - tasks)
    )
    if commit:
        session.commit()
    else:
        session.flush()


def reserve_judge_calls(session: Session, cap: int, needed: int,
                        *, commit: bool = True) -> bool:
    """Reserve a whole run of judge calls atomically at submission.

    Without this, two queued runs could each pass a remaining check
    and together oversubscribe the day. Reserved calls count against
    remaining until consumed by a real call or released at a terminal
    state. Returns False, booking nothing, when they do not fit.
    """
    if needed <= 0:
        return True
    day = today_utc()
    _ensure_judge_row(session, day, cap)
    result = session.execute(
        update(JudgeQuota)
        .where(
            JudgeQuota.day == day,
            JudgeQuota.calls + JudgeQuota.reserved + needed <= cap,
        )
        .values(reserved=JudgeQuota.reserved + needed, cap=cap)
    )
    if commit:
        session.commit()
    else:
        session.flush()
    return result.rowcount == 1


def release_judge_calls(session: Session, needed: int,
                        *, commit: bool = True) -> None:
    """Refund judge calls reserved today, never below zero."""
    if needed <= 0:
        return
    session.execute(
        update(JudgeQuota)
        .where(
            JudgeQuota.day == today_utc(),
            JudgeQuota.reserved >= needed,
        )
        .values(reserved=JudgeQuota.reserved - needed)
    )
    if commit:
        session.commit()
    else:
        session.flush()


def consume_judge_reservation(session: Session, run_id: str) -> bool:
    """Turn one reserved call for this run into a spent call.

    Both counters move in one transaction, so remaining never
    double counts and never frees a call that is about to be made.
    """
    day = today_utc()
    run = session.get(Run, run_id)
    if (
        run is None or not run.judge_reserved
        or run.judge_reservation_day != day
    ):
        return False
    updated = session.execute(
        update(Run)
        .where(Run.id == run_id, Run.judge_reserved > 0)
        .values(judge_reserved=Run.judge_reserved - 1)
    )
    if updated.rowcount != 1:
        session.rollback()
        return False
    session.execute(
        update(JudgeQuota)
        .where(JudgeQuota.day == day, JudgeQuota.reserved > 0)
        .values(
            reserved=JudgeQuota.reserved - 1,
            calls=JudgeQuota.calls + 1,
        )
    )
    session.commit()
    return True


def release_judge_reservation(session: Session, run: Run) -> int:
    """Release a run's unused reservation at a terminal state."""
    amount = run.judge_reserved or 0
    day = run.judge_reservation_day
    if amount <= 0:
        return 0
    run.judge_reserved = 0
    if day:
        session.execute(
            update(JudgeQuota)
            .where(JudgeQuota.day == day, JudgeQuota.reserved >= amount)
            .values(reserved=JudgeQuota.reserved - amount)
        )
    session.commit()
    return amount


def tenant_key_for(key_row) -> str:
    if getattr(key_row, "org_id", None):
        return f"org:{key_row.org_id}"
    if getattr(key_row, "user_id", None):
        return f"user:{key_row.user_id}"
    return f"key:{key_row.id}"


def tenant_tasks_today(session: Session, tenant_key: str) -> int:
    row = session.get(TenantUsage, (tenant_key, today_utc()))
    return row.tasks_submitted if row is not None else 0


def reserve_tenant_tasks_capped(session: Session, tenant_key: str,
                                tasks: int, cap: int,
                                *, commit: bool = True) -> bool:
    """Atomically book aggregate tenant tasks, or book nothing."""
    day = today_utc()
    if session.get(TenantUsage, (tenant_key, day)) is None:
        _insert_if_missing(
            session,
            TenantUsage(tenant_key=tenant_key, day=day,
                        tasks_submitted=0),
        )
    result = session.execute(
        update(TenantUsage)
        .where(
            TenantUsage.tenant_key == tenant_key,
            TenantUsage.day == day,
            TenantUsage.tasks_submitted + tasks <= cap,
        )
        .values(tasks_submitted=TenantUsage.tasks_submitted + tasks)
    )
    if commit:
        session.commit()
    else:
        session.flush()
    return result.rowcount == 1


def release_tenant_tasks(session: Session, tenant_key: str,
                         tasks: int, *, commit: bool = True) -> None:
    if tasks <= 0:
        return
    session.execute(
        update(TenantUsage)
        .where(
            TenantUsage.tenant_key == tenant_key,
            TenantUsage.day == today_utc(),
            TenantUsage.tasks_submitted >= tasks,
        )
        .values(tasks_submitted=TenantUsage.tasks_submitted - tasks)
    )
    if commit:
        session.commit()
    else:
        session.flush()
