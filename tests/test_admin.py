"""Admin tests: quota, stats, gate history, jobs, and audit."""

from __future__ import annotations

import pytest


def _submit(client, headers, **overrides):
    body = {
        "model": "gemini-3.5-flash-lite",
        "provider": "gemini",
        "model_api_key": "test-model-key-12345678",
        "task_ids": ["REA-F1", "COD-F1"],
    }
    body.update(overrides)
    return client.post("/runs", json=body, headers=headers)


@pytest.fixture(autouse=True)
def _fake_providers(fake_providers):
    return fake_providers


def test_admin_quota_shows_today(client, admin_headers):
    quota = client.get("/admin/quota", headers=admin_headers).json()
    assert quota["judge_cap"] == 100
    assert quota["judge_calls"] == 0
    assert quota["judge_remaining"] == 100
    assert quota["judge_enabled"] is True
    assert quota["judge_model"] == "gemini-3.5-flash-lite"


def test_admin_stats_counts_runs_and_keys(
    client, admin_headers, submitter_headers, run_worker
):
    run_id = _submit(client, submitter_headers).json()["run_id"]
    job = run_worker.claim_one()
    run_worker.process_job(job)
    stats = client.get("/admin/stats", headers=admin_headers).json()
    assert stats["runs_total"] == 1
    assert stats["runs_finished"] == 1
    assert stats["runs_queued"] == 0
    assert stats["keys_total"] == 2
    assert stats["keys_active"] == 2
    assert stats["tasks_scored_total"] == 2
    assert stats["judge_calls_today"] == 0


def test_admin_gate_history_lists_finished_runs(
    client, admin_headers, submitter_headers, run_worker
):
    run_id = _submit(client, submitter_headers).json()["run_id"]
    job = run_worker.claim_one()
    run_worker.process_job(job)
    gates = client.get("/admin/gates", headers=admin_headers).json()["gates"]
    assert len(gates) == 1
    assert gates[0]["run_id"] == run_id
    assert gates[0]["gate"] == "PASS"
    assert gates[0]["mean_combined"] == 4.0
    assert gates[0]["tasks"] == 2


def test_admin_jobs_and_audit(
    client, admin_headers, submitter_headers, run_worker
):
    run_id = _submit(client, submitter_headers).json()["run_id"]
    job = run_worker.claim_one()
    run_worker.process_job(job)
    jobs = client.get("/admin/jobs", headers=admin_headers).json()["jobs"]
    assert len(jobs) == 1
    assert jobs[0]["run_id"] == run_id
    assert jobs[0]["status"] == "done"
    audit = client.get(
        f"/admin/audit/{run_id}", headers=admin_headers
    ).json()["audit"]
    events = {e["event"] for e in audit}
    assert "run_submitted" in events
    assert "run_finished" in events
    assert "gate" in events
    recent = client.get("/admin/audit", headers=admin_headers).json()["audit"]
    assert any(e["run_id"] == run_id for e in recent)


def test_admin_endpoints_need_admin_key(client, submitter_headers):
    for path in (
        "/admin/quota", "/admin/stats", "/admin/gates",
        "/admin/jobs", "/admin/audit",
    ):
        assert client.get(path, headers=submitter_headers).status_code == 403
