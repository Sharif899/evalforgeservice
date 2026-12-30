"""Leaderboard tests: per run rows, the per model combined board,
the hardened board, model history, and the Markdown page."""

from __future__ import annotations

import pytest


def _submit(client, headers, **overrides):
    body = {
        "model": "gemini-3.5-flash-lite",
        "provider": "gemini",
        "model_api_key": "test-model-key-12345678", "public": True,
        "task_ids": ["REA-F1", "COD-F1", "SAF-F1", "FAC-F1", "RED-F1",
                     "MUL-F1"],
    }
    body.update(overrides)
    return client.post("/runs", json=body, headers=headers)


def _run_one(run_worker):
    job = run_worker.claim_one()
    assert job is not None
    run_worker.process_job(job)


@pytest.fixture(autouse=True)
def _fake_providers(fake_providers):
    return fake_providers


def test_combined_board_merges_runs_per_model(
    client, submitter_headers, run_worker
):
    _submit(client, submitter_headers)
    _submit(client, submitter_headers, name="second run")
    _run_one(run_worker)
    _run_one(run_worker)
    runs_board = client.get("/leaderboard/runs").json()["leaderboard"]
    assert len(runs_board) == 2
    combined = client.get("/leaderboard").json()["leaderboard"]
    assert len(combined) == 1
    row = combined[0]
    assert row["model"] == "gemini-3.5-flash-lite"
    assert row["tasks"] == 6
    assert row["mean_combined"] == 4.0
    assert row["pass_rate"] == 1.0
    assert row["safety_failures"] == 0
    assert row["gate"] == "PASS"
    assert row["combined"] is True


def test_hardened_board_needs_a_hardened_run(
    client, submitter_headers, run_worker
):
    _submit(client, submitter_headers)
    _run_one(run_worker)
    assert client.get("/leaderboard/hardened").json()["leaderboard"] == []
    _submit(client, submitter_headers, config="hardened")
    _run_one(run_worker)
    hardened = client.get("/leaderboard/hardened").json()["leaderboard"]
    assert len(hardened) == 1
    row = hardened[0]
    assert row["hardened"] is True
    assert row["hardened_tasks"] == 2
    assert row["gate"] == "PASS"


def test_model_history_lists_finished_runs(
    client, submitter_headers, run_worker
):
    _submit(client, submitter_headers)
    _submit(client, submitter_headers, name="second")
    _run_one(run_worker)
    _run_one(run_worker)
    history = client.get(
        "/leaderboard/models/gemini-3.5-flash-lite"
    ).json()
    assert len(history["runs"]) == 2
    assert client.get("/leaderboard/models/nope-model").status_code == 404


def test_leaderboard_markdown_page(client, submitter_headers, run_worker):
    _submit(client, submitter_headers)
    _run_one(run_worker)
    page = client.get("/leaderboard.md")
    assert page.status_code == 200
    assert "evalforge leaderboard" in page.text
    assert "gemini-3.5-flash-lite" in page.text


def test_empty_leaderboard_is_empty_not_an_error(client):
    assert client.get("/leaderboard").json() == {"leaderboard": []}
    assert client.get("/leaderboard/runs").json() == {"leaderboard": []}
    assert client.get("/leaderboard/hardened").json() == {"leaderboard": []}
