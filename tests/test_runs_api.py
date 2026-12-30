"""Run API tests: submission validation, status, detail, results
pagination, and cancellation."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _fake_providers(fake_providers):
    # Submissions validate the model key against the provider; the
    # fake answers True so tests never touch the network.
    return fake_providers


def _submit(client, headers, **overrides):
    body = {
        "model": "gemini-3.5-flash-lite",
        "provider": "gemini",
        "model_api_key": "test-model-key-12345678", "public": True,
        "task_ids": ["REA-F1"],
    }
    body.update(overrides)
    return client.post("/runs", json=body, headers=headers)


def test_submit_unknown_suite_is_400(client, submitter_headers):
    reply = _submit(
        client, submitter_headers, suites=["nope"], task_ids=None
    )
    assert reply.status_code == 400
    assert "unknown suite" in reply.json()["detail"]


def test_submit_unknown_model_is_400(client, submitter_headers):
    reply = _submit(client, submitter_headers, model="nope-model")
    assert reply.status_code == 400


def test_submit_unknown_provider_is_400(client, submitter_headers):
    reply = _submit(client, submitter_headers, provider="nope")
    assert reply.status_code == 400


def test_submit_unknown_task_id_is_400(client, submitter_headers):
    reply = _submit(client, submitter_headers, task_ids=["NOPE-1"])
    assert reply.status_code == 400


def test_submit_empty_suites_is_422(client, submitter_headers):
    reply = _submit(client, submitter_headers, suites=[], task_ids=None)
    assert reply.status_code == 422


def test_submit_unknown_config_is_422(client, submitter_headers):
    reply = _submit(client, submitter_headers, config="nope")
    assert reply.status_code == 422


def test_submit_short_model_key_is_422(client, submitter_headers):
    reply = _submit(client, submitter_headers, model_api_key="short")
    assert reply.status_code == 422


def test_submit_ok_is_queued_with_counts(client, submitter_headers):
    reply = _submit(
        client, submitter_headers, task_ids=["REA-F1", "COD-F1"]
    )
    assert reply.status_code == 202, reply.text
    data = reply.json()
    assert data["status"] == "queued"
    assert data["tasks"] == 2
    assert data["queue_position"] == 0
    assert data["model"] == "gemini-3.5-flash-lite"
    assert data["judge_enabled"] is True
    assert "model_api_key" not in reply.text


def test_submit_suites_filter_counts_tasks(client, submitter_headers):
    reply = _submit(
        client, submitter_headers, suites=["reasoning"], task_ids=None
    )
    assert reply.status_code == 202
    assert reply.json()["tasks"] == 1


def test_submit_all_suites_is_six_tasks(client, submitter_headers):
    reply = _submit(client, submitter_headers, task_ids=None)
    assert reply.status_code == 202
    assert reply.json()["tasks"] == 6


def test_run_status_and_detail(client, submitter_headers):
    run_id = _submit(
        client, submitter_headers, task_ids=["REA-F1"]
    ).json()["run_id"]
    status = client.get(f"/runs/{run_id}/status")
    assert status.status_code == 200
    assert status.json()["status"] == "queued"
    assert status.json()["total_tasks"] == 1
    detail = client.get(f"/runs/{run_id}")
    assert detail.status_code == 200
    assert detail.json()["results"] == []
    assert detail.json()["gate"] is None
    assert detail.json()["audit"]


def test_unknown_run_is_404(client):
    assert client.get("/runs/nope12345678").status_code == 404
    assert client.get("/runs/nope12345678/status").status_code == 404
    assert client.get("/runs/nope12345678/results").status_code == 404


def test_list_runs(client, submitter_headers):
    first = _submit(
        client, submitter_headers, task_ids=["REA-F1"]
    ).json()["run_id"]
    second = _submit(
        client, submitter_headers, task_ids=["COD-F1"]
    ).json()["run_id"]
    listed = client.get("/runs").json()
    assert listed["total"] == 2
    ids = {r["run_id"] for r in listed["runs"]}
    assert {first, second} <= ids
    filtered = client.get("/runs?status=queued").json()
    assert filtered["total"] == 2
    filtered = client.get("/runs?status=finished").json()
    assert filtered["total"] == 0


def test_cancel_by_owner_works(client, submitter_headers):
    run_id = _submit(
        client, submitter_headers, task_ids=["REA-F1"]
    ).json()["run_id"]
    cancelled = client.post(
        f"/runs/{run_id}/cancel", headers=submitter_headers
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "failed"
    assert "cancelled" in cancelled.json()["error"]
    again = client.post(
        f"/runs/{run_id}/cancel", headers=submitter_headers
    )
    assert again.status_code == 409


def test_cancel_by_other_key_is_403(client, submitter_headers, admin_headers):
    run_id = _submit(
        client, submitter_headers, task_ids=["REA-F1"]
    ).json()["run_id"]
    other = client.post(
        "/admin/keys",
        json={"name": "other", "daily_task_cap": 180},
        headers=admin_headers,
    ).json()["key"]
    reply = client.post(
        f"/runs/{run_id}/cancel", headers={"X-Api-Key": other}
    )
    assert reply.status_code == 403


def test_cancel_by_admin_works(client, submitter_headers, admin_headers):
    run_id = _submit(
        client, submitter_headers, task_ids=["REA-F1"]
    ).json()["run_id"]
    reply = client.post(
        f"/runs/{run_id}/cancel", headers=admin_headers
    )
    assert reply.status_code == 200
    assert reply.json()["status"] == "failed"


def test_cancel_unknown_run_is_404(client, submitter_headers):
    assert client.post(
        "/runs/nope12345678/cancel", headers=submitter_headers
    ).status_code == 404
