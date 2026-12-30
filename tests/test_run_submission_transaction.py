"""Regression tests for the live private run 500.

Production Postgres rejected the jobs insert because the runs row
it references had not been flushed yet, and the tenant, judge and
key usage booked before that insert had already committed, so a
failed submission still consumed the day. SQLite tests missed the
foreign key failure because foreign keys were not enforced.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text


@pytest.fixture(autouse=True)
def _fake_providers(fake_providers):
    return fake_providers


def _submit(client, headers):
    return client.post(
        "/runs",
        json={
            "model": "gemini-3.5-flash-lite",
            "provider": "gemini",
            "model_api_key": "test-model-key-12345678",
            "task_ids": ["REA-F1"],
        },
        headers=headers,
    )


def _counts(app):
    from evalforgeservice import quotas
    from evalforgeservice.dbmodels import Job, Run

    state = app.state.app_state
    with state.database.session() as session:
        return {
            "runs": session.query(Run).count(),
            "jobs": session.query(Job).count(),
            "judge_reserved": quotas.judge_usage(
                session, state.settings.judge_daily_cap
            )["reserved"],
        }


def test_sqlite_enforces_foreign_keys(app):
    state = app.state.app_state
    with state.database.engine.connect() as connection:
        assert connection.execute(
            text("PRAGMA foreign_keys")
        ).scalar() == 1


def test_private_run_stores_run_and_job_together(
        client, submitter_headers, app):
    reply = _submit(client, submitter_headers)
    assert reply.status_code == 202, reply.text
    assert reply.json()["visibility"] == "private"
    assert _counts(app) == {
        "runs": 1, "jobs": 1, "judge_reserved": 1,
    }
    usage = client.get(
        "/usage/me", headers=submitter_headers
    ).json()
    assert usage["tasks_submitted_today"] == 1


def test_failed_submission_refunds_all_usage(
        app, submitter_headers, monkeypatch):
    from evalforgeservice.services import runs as run_service

    def broken_job(**_kwargs):
        raise RuntimeError("job store failed")

    monkeypatch.setattr(run_service, "Job", broken_job)
    client = TestClient(app, raise_server_exceptions=False)
    reply = _submit(client, submitter_headers)
    assert reply.status_code == 500
    # Nothing half stored, and tenant, judge and key usage all
    # refunded by the rollback.
    assert _counts(app) == {
        "runs": 0, "jobs": 0, "judge_reserved": 0,
    }
    usage = client.get(
        "/usage/me", headers=submitter_headers
    ).json()
    assert usage["tasks_submitted_today"] == 0
    # The same submission succeeds once the failure is gone, and
    # books usage exactly once.
    monkeypatch.undo()
    reply = _submit(client, submitter_headers)
    assert reply.status_code == 202, reply.text
    assert _counts(app) == {
        "runs": 1, "jobs": 1, "judge_reserved": 1,
    }
    usage = client.get(
        "/usage/me", headers=submitter_headers
    ).json()
    assert usage["tasks_submitted_today"] == 1
