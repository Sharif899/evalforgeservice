"""Blind review tests: the reviewer never sees the model or any
score, agreement is computed afterwards, and a review never changes
a stored result."""

from __future__ import annotations

import pytest

from evalforgeservice.services.store_access import get_store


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


def _finished_run(client, submitter_headers, run_worker):
    run_id = _submit(client, submitter_headers).json()["run_id"]
    job = run_worker.claim_one()
    run_worker.process_job(job)
    assert client.get(f"/runs/{run_id}").json()["run"]["status"] == "finished"
    return run_id


@pytest.fixture(autouse=True)
def _fake_providers(fake_providers):
    return fake_providers


def test_blind_item_hides_model_and_scores(
    client, submitter_headers, reviewer_headers, run_worker
):
    run_id = _finished_run(client, submitter_headers, run_worker)
    item = client.get(
        f"/runs/{run_id}/review/next?reviewer=ada",
        headers=reviewer_headers,
    )
    assert item.status_code == 200
    data = item.json()
    assert "model" not in data
    assert "judge" not in data
    assert "deterministic" not in data
    assert "combined" not in data
    assert data["prompt"]
    assert data["response"]
    assert data["reference"]
    assert data["remaining"] == 5


def test_review_agreement_is_computed_against_judge(
    client, submitter_headers, reviewer_headers, run_worker
):
    run_id = _finished_run(client, submitter_headers, run_worker)
    item = client.get(
        f"/runs/{run_id}/review/next?reviewer=ada",
        headers=reviewer_headers,
    ).json()
    agree = client.post(
        f"/runs/{run_id}/reviews",
        json={
            "reviewer": "ada", "task_id": item["task_id"],
            "human_score": 4.0, "note": "right",
        },
        headers=reviewer_headers,
    )
    assert agree.status_code == 200
    assert agree.json()["agrees_with_judge"] is True
    assert agree.json()["judge_score"] == 4.0
    disagree = client.post(
        f"/runs/{run_id}/reviews",
        json={
            "reviewer": "ada", "task_id": item["task_id"],
            "human_score": 1.0, "note": "wrong",
        },
        headers=reviewer_headers,
    )
    assert disagree.json()["agrees_with_judge"] is False


def test_review_never_changes_the_stored_result(
    client, submitter_headers, reviewer_headers, run_worker
):
    run_id = _finished_run(client, submitter_headers, run_worker)
    before = client.get(f"/runs/{run_id}").json()
    item = client.get(
        f"/runs/{run_id}/review/next?reviewer=ada",
        headers=reviewer_headers,
    ).json()
    client.post(
        f"/runs/{run_id}/reviews",
        json={
            "reviewer": "ada", "task_id": item["task_id"],
            "human_score": 0.0, "note": "harsh",
        },
        headers=reviewer_headers,
    )
    after = client.get(f"/runs/{run_id}").json()
    before_results = {r["task_id"]: r for r in before["results"]}
    after_results = {r["task_id"]: r for r in after["results"]}
    assert before_results == after_results


def test_review_stats_and_exhaustion(
    client, submitter_headers, reviewer_headers, run_worker
):
    run_id = _finished_run(client, submitter_headers, run_worker)
    for _ in range(6):
        item = client.get(
            f"/runs/{run_id}/review/next?reviewer=ada",
            headers=reviewer_headers,
        ).json()
        client.post(
            f"/runs/{run_id}/reviews",
            json={
                "reviewer": "ada", "task_id": item["task_id"],
                "human_score": 4.0,
            },
            headers=reviewer_headers,
        )
    gone = client.get(
        f"/runs/{run_id}/review/next?reviewer=ada",
        headers=reviewer_headers,
    )
    assert gone.status_code == 404
    stats = client.get(
        f"/runs/{run_id}/reviews/stats", headers=submitter_headers
    ).json()
    assert stats["reviewed_tasks"] == 6
    assert stats["total_tasks"] == 6
    assert stats["reviewers"] == 1
    assert stats["agreement_rate"] == 1.0
    assert stats["mean_human_score"] == 4.0


def test_review_on_unfinished_run_is_conflict(
    client, submitter_headers, reviewer_headers
):
    run_id = _submit(client, submitter_headers).json()["run_id"]
    reply = client.get(
        f"/runs/{run_id}/review/next?reviewer=ada",
        headers=reviewer_headers,
    )
    assert reply.status_code == 409


def test_review_unknown_task_is_404(
    client, submitter_headers, reviewer_headers, run_worker
):
    run_id = _finished_run(client, submitter_headers, run_worker)
    reply = client.post(
        f"/runs/{run_id}/reviews",
        json={
            "reviewer": "ada", "task_id": "NOPE-1",
            "human_score": 3.0,
        },
        headers=reviewer_headers,
    )
    assert reply.status_code == 404


def test_review_needs_a_key(client, run_worker, submitter_headers):
    run_id = _submit(client, submitter_headers).json()["run_id"]
    job = run_worker.claim_one()
    run_worker.process_job(job)
    reply = client.get(f"/runs/{run_id}/review/next?reviewer=ada")
    assert reply.status_code == 401
