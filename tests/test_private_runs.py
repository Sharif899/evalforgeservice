"""Owner scoped private runs, idempotency, judge reservation,
worker lease, input limits and judge rationale."""

from __future__ import annotations

import time

import pytest


@pytest.fixture(autouse=True)
def _fake_providers(fake_providers):
    return fake_providers


def _submit(client, headers, **overrides):
    body = {
        "model": "gemini-3.5-flash-lite",
        "provider": "gemini",
        "model_api_key": "test-model-key-12345678",
        "task_ids": ["REA-F1"],
    }
    body.update(overrides)
    extra = body.pop("_headers", {})
    return client.post(
        "/runs", json=body, headers={**headers, **extra}
    )


def _other_headers(client, admin_headers):
    key = client.post(
        "/admin/keys",
        json={"name": "other", "daily_task_cap": 180},
        headers=admin_headers,
    ).json()["key"]
    return {"X-Api-Key": key}


def test_private_by_default_owner_only(
        client, submitter_headers, admin_headers):
    reply = _submit(client, submitter_headers)
    assert reply.status_code == 202, reply.text
    assert reply.json()["visibility"] == "private"
    run_id = reply.json()["run_id"]
    other = _other_headers(client, admin_headers)
    for path in (
        f"/runs/{run_id}", f"/runs/{run_id}/status",
        f"/runs/{run_id}/results", f"/runs/{run_id}/report.json",
        f"/runs/{run_id}/report.pdf", f"/runs/{run_id}/reviews",
        f"/runs/{run_id}/calibration",
    ):
        assert client.get(path).status_code == 404, path
        assert client.get(path, headers=other).status_code == 404, path
        assert client.get(
            path, headers=submitter_headers
        ).status_code == 200, path
        assert client.get(
            path, headers=admin_headers
        ).status_code == 200, path
    assert client.get("/runs").json()["total"] == 0
    assert client.get(
        "/runs", headers=submitter_headers
    ).json()["total"] == 1
    assert client.get("/runs", headers=other).json()["total"] == 0
    compare = client.get(
        "/compare", params={"base": run_id, "candidate": run_id}
    )
    assert compare.status_code == 404


def test_public_optin_is_readable_and_on_board(
        client, submitter_headers, run_worker):
    run_id = _submit(
        client, submitter_headers, public=True
    ).json()["run_id"]
    job = run_worker.claim_one()
    run_worker.process_job(job)
    assert client.get(f"/runs/{run_id}").status_code == 200
    board = client.get("/leaderboard").json()["leaderboard"]
    assert [row["run_id"] for row in board] == [run_id]
    detail = client.get(f"/runs/{run_id}").json()
    assert detail["results"][0]["judge_reason"] == "correct"


def test_private_finished_run_stays_off_board(
        client, submitter_headers, run_worker):
    run_id = _submit(client, submitter_headers).json()["run_id"]
    run_worker.process_job(run_worker.claim_one())
    assert client.get("/leaderboard").json()["leaderboard"] == []
    assert client.get("/leaderboard/runs").json()["leaderboard"] == []
    detail = client.get(
        f"/runs/{run_id}", headers=submitter_headers
    ).json()
    assert detail["run"]["status"] == "finished"


def test_idempotency_replay_and_conflict(client, submitter_headers):
    headers = {"Idempotency-Key": "order-123"}
    first = _submit(client, submitter_headers, _headers=headers)
    second = _submit(client, submitter_headers, _headers=headers)
    assert first.status_code == second.status_code == 202
    assert first.json()["run_id"] == second.json()["run_id"]
    usage = client.get(
        "/usage/me", headers=submitter_headers
    ).json()
    assert usage["tasks_submitted_today"] == 1
    conflict = _submit(
        client, submitter_headers, task_ids=["COD-F1"],
        _headers=headers,
    )
    assert conflict.status_code == 409


def test_submission_rate_limit(client, submitter_headers, app):
    app.state.app_state.settings.submissions_per_minute = 1
    assert _submit(client, submitter_headers).status_code == 202
    reply = _submit(client, submitter_headers)
    assert reply.status_code == 429
    assert reply.headers["retry-after"] == "60"


def test_judge_model_allowlist(client, submitter_headers):
    reply = _submit(
        client, submitter_headers,
        judge_model="gemini-expensive-ultra",
    )
    assert reply.status_code == 400
    assert "allowlisted" in reply.json()["detail"]
    ok = _submit(
        client, submitter_headers,
        judge_model="openai/gpt-oss-120b",
    )
    assert ok.status_code == 202, ok.text


def test_input_limits_and_unknown_fields(client, submitter_headers):
    assert _submit(
        client, submitter_headers, name="x" * 301
    ).status_code == 422
    assert _submit(
        client, submitter_headers,
        task_ids=["REA-F1", "REA-F1"],
    ).status_code == 422
    body = {
        "model": "gemini-3.5-flash-lite", "provider": "gemini",
        "model_api_key": "test-model-key-12345678",
        "task_ids": ["REA-F1"], "surprise": True,
    }
    assert client.post(
        "/runs", json=body, headers=submitter_headers
    ).status_code == 422


def test_judge_reservation_blocks_and_releases(
        client, submitter_headers, app):
    from evalforgeservice import quotas

    state = app.state.app_state
    state.settings.judge_daily_cap = 1
    first = _submit(client, submitter_headers)
    assert first.status_code == 202, first.text
    second = _submit(client, submitter_headers)
    assert second.status_code == 429
    with state.database.session() as session:
        usage = quotas.judge_usage(session, 1)
    assert usage["reserved"] == 1 and usage["remaining"] == 0
    cancelled = client.post(
        f"/runs/{first.json()['run_id']}/cancel",
        headers=submitter_headers,
    )
    assert cancelled.status_code == 200
    with state.database.session() as session:
        usage = quotas.judge_usage(session, 1)
    assert usage["reserved"] == 0 and usage["remaining"] == 1


def test_worker_lease_not_stolen_until_expiry(
        client, submitter_headers, app, run_worker):
    from evalforgeservice.dbmodels import Job

    _submit(client, submitter_headers)
    job = run_worker.claim_one()
    assert job["lease_expires_at"] > time.time()
    run_worker.recover_stale_jobs()
    state = app.state.app_state
    with state.database.session() as session:
        row = session.get(Job, job["id"])
        assert row.status == "claimed"
        row.lease_expires_at = time.time() - 1
        session.commit()
    run_worker.recover_stale_jobs()
    with state.database.session() as session:
        row = session.get(Job, job["id"])
        assert row.status == "queued"
        assert row.lease_expires_at is None
