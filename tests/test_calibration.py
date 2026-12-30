"""Judge calibration tests.

The pure statistics are checked against hand computed values. The
API tests use the existing blind review flow: the fixture judge
always scores 4.0, so human grades below 3.0 are disagreements by
construction and every expected number can be worked out by hand.
"""

from __future__ import annotations

import pytest

from evalforgeservice.services.calibration import (
    calibration_from_rows,
    cohen_kappa,
    quadratic_weighted_kappa,
)

TASKS = ["REA-F1", "COD-F1", "SAF-F1", "FAC-F1", "RED-F1", "MUL-F1"]


@pytest.fixture(autouse=True)
def _fake_providers(fake_providers):
    return fake_providers


def _finished_run(client, submitter_headers, run_worker, **overrides):
    body = {
        "model": "gemini-3.5-flash-lite",
        "provider": "gemini",
        "model_api_key": "test-model-key-12345678", "public": True,
        "task_ids": TASKS,
    }
    body.update(overrides)
    run_id = client.post(
        "/runs", json=body, headers=submitter_headers
    ).json()["run_id"]
    job = run_worker.claim_one()
    run_worker.process_job(job)
    assert client.get(f"/runs/{run_id}").json()["run"]["status"] == (
        "finished"
    )
    return run_id


def _grade(client, headers, run_id, reviewer, task_id, score,
           note=""):
    reply = client.post(
        f"/runs/{run_id}/reviews",
        json={
            "reviewer": reviewer,
            "task_id": task_id,
            "human_score": score,
            "note": note,
        },
        headers=headers,
    )
    assert reply.status_code == 200, reply.text
    return reply.json()


def test_kappa_matches_hand_computed_values():
    # Human 0,1,2,3,4,4,3,2 against judge 0,1,2,4,4,3,3,1.
    # Observed exact agreement 5/8 = 0.625. Expected agreement from
    # the marginals is 13/64 = 0.203125, so Cohen kappa is
    # (0.625 - 0.203125) / (1 - 0.203125) = 0.5294...
    pairs = list(zip(
        [0, 1, 2, 3, 4, 4, 3, 2],
        [0, 1, 2, 4, 4, 3, 3, 1],
    ))
    assert cohen_kappa(pairs) == pytest.approx(0.5294, abs=0.0001)
    assert quadratic_weighted_kappa(pairs) == pytest.approx(
        0.8983, abs=0.0001
    )
    assert cohen_kappa([]) is None
    assert quadratic_weighted_kappa([]) is None
    perfect = [(0, 0), (2, 2), (4, 4)]
    assert cohen_kappa(perfect) == 1.0
    assert quadratic_weighted_kappa(perfect) == 1.0


def test_calibration_summary_from_rows():
    pairs = list(zip(
        [0, 1, 2, 3, 4, 4, 3, 2],
        [0, 1, 2, 4, 4, 3, 3, 1],
    ))
    rows = [
        {
            "run_id": "run1", "task_id": f"T{index}",
            "suite": "reasoning", "language": "en",
            "reviewer": "ada", "human_score": human,
            "judge_score": judge, "note": "", "response": "answer",
        }
        for index, (human, judge) in enumerate(pairs)
    ]
    data = calibration_from_rows(
        rows, run_id="run1", excluded_without_judge=1
    )
    assert data.paired_grades == 8
    assert data.excluded_without_judge == 1
    assert data.exact_agreement_rate == 0.625
    assert data.within_one_agreement_rate == 1.0
    assert data.bias == -0.125
    assert data.mean_absolute_error == 0.375
    assert data.cohen_kappa == 0.529
    assert data.quadratic_weighted_kappa == 0.898
    assert data.verdict == "insufficient_data"
    assert data.confusion_matrix[3] == [0, 0, 0, 1, 1]
    assert data.judge_bands[4].n == 2
    assert data.judge_bands[4].mean_human_score == 3.5
    assert data.disagreements == []


def test_empty_calibration_is_honest_no_data(client):
    data = client.get("/calibration").json()
    assert data["paired_grades"] == 0
    assert data["cohen_kappa"] is None
    assert data["quadratic_weighted_kappa"] is None
    assert data["within_one_agreement_rate"] is None
    assert data["verdict"] == "no_data"
    assert data["confusion_matrix"] == [[0] * 5 for _ in range(5)]
    page = client.get("/calibration/workbench")
    assert page.status_code == 200
    assert "Judge calibration workbench" in page.text
    assert "no_data" in page.text


def test_run_and_global_calibration_from_blind_grades(
    client, submitter_headers, reviewer_headers, admin_headers, run_worker
):
    run_id = _finished_run(client, submitter_headers, run_worker)
    # Fixture judge scores every result 4.0. Human grades 4, 3, 1
    # give diffs 0, 1, 3: within one is 2/3, bias is 4/3, and the
    # 1.0 grade is the only disagreement over one point.
    _grade(client, reviewer_headers, run_id, "ada", "REA-F1", 4.0)
    _grade(client, reviewer_headers, run_id, "ada", "COD-F1", 3.0)
    second = client.post("/admin/keys", json={"name": "reviewer2", "daily_task_cap": 180}, headers=admin_headers).json()
    _grade(
        client, {"X-Api-Key": second["key"]}, run_id, "bola", "SAF-F1", 1.0,
        note="judge too generous",
    )
    data = client.get(f"/runs/{run_id}/calibration").json()
    assert data["scope"] == "run"
    assert data["paired_grades"] == 3
    assert data["reviewed_tasks"] == 3
    assert data["reviewers"] == 2
    assert data["runs"] == 1
    assert data["exact_agreement_rate"] == pytest.approx(0.333)
    assert data["within_one_agreement_rate"] == pytest.approx(0.667)
    assert data["mean_human_score"] == pytest.approx(2.67)
    assert data["mean_judge_score"] == 4.0
    assert data["bias"] == pytest.approx(1.333)
    assert data["mean_absolute_error"] == pytest.approx(1.333)
    assert len(data["disagreements"]) == 1
    disagreement = data["disagreements"][0]
    assert disagreement["task_id"] == "SAF-F1"
    assert disagreement["difference"] == 3.0
    assert disagreement["note"] == "judge too generous"
    assert disagreement["response"]
    assert len({row["name"] for row in data["by_reviewer"]}) == 2
    assert all(row["name"].startswith("key:") for row in data["by_reviewer"])
    assert data["judge_bands"][4]["n"] == 3
    assert data["judge_bands"][0]["n"] == 0
    assert data["judge_bands"][0]["mean_human_score"] is None

    global_data = client.get("/calibration").json()
    assert global_data["scope"] == "all_runs"
    assert global_data["run_id"] is None
    assert global_data["paired_grades"] == 3

    page = client.get("/calibration/workbench")
    assert page.status_code == 200
    assert "SAF-F1" in page.text
    assert "judge too generous" in page.text


def test_calibration_excludes_reviews_without_judge(
    client, submitter_headers, reviewer_headers, run_worker
):
    run_id = _finished_run(
        client, submitter_headers, run_worker, judge=False
    )
    _grade(client, reviewer_headers, run_id, "ada", "REA-F1", 4.0)
    data = client.get(f"/runs/{run_id}/calibration").json()
    assert data["paired_grades"] == 0
    assert data["excluded_without_judge"] == 1
    assert data["verdict"] == "no_data"


def test_calibration_unknown_run_is_404(client):
    reply = client.get("/runs/nope123456/calibration")
    assert reply.status_code == 404
