"""Rate limit tests: the per key daily task cap, and the judge quota
guard at submission."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from conftest import ADMIN_KEY, make_test_settings
from evalforgeservice.main import create_app


def _submit(client, headers, **overrides):
    body = {
        "model": "gemini-3.5-flash-lite",
        "provider": "gemini",
        "model_api_key": "test-model-key-12345678",
        "task_ids": ["REA-F1"],
    }
    body.update(overrides)
    return client.post("/runs", json=body, headers=headers)


@pytest.fixture(autouse=True)
def _fake_providers(fake_providers):
    return fake_providers


def test_per_key_daily_task_cap_is_enforced(
    client, admin_headers
):
    key = client.post(
        "/admin/keys",
        json={"name": "capped", "daily_task_cap": 3},
        headers=admin_headers,
    ).json()["key"]
    headers = {"X-Api-Key": key}
    assert _submit(
        client, headers, task_ids=["REA-F1", "COD-F1"]
    ).status_code == 202
    assert _submit(
        client, headers, task_ids=["SAF-F1", "FAC-F1"]
    ).status_code == 429
    assert _submit(client, headers, task_ids=["MUL-F1"]).status_code == 202
    reply = _submit(client, headers, task_ids=["RED-F1"])
    assert reply.status_code == 429
    assert "daily task cap" in reply.json()["detail"]


def test_judge_cap_refuses_a_run_it_cannot_fully_judge(tmp_path):
    settings = make_test_settings(tmp_path, judge_daily_cap=2)
    application = create_app(settings)
    state = application.state.app_state
    from conftest import fake_judge_call

    state.judge_service.callable = lambda model=None, run_id=None: fake_judge_call
    state.judge_service.available = lambda: True
    api = TestClient(application)
    key = api.post(
        "/admin/keys",
        json={"name": "tester", "daily_task_cap": 180},
        headers={"X-Api-Key": ADMIN_KEY},
    ).json()["key"]
    headers = {"X-Api-Key": key}
    too_big = _submit(
        api, headers,
        task_ids=["REA-F1", "COD-F1", "SAF-F1", "FAC-F1", "RED-F1", "MUL-F1"],
    )
    assert too_big.status_code == 429
    assert "judge daily cap" in too_big.json()["detail"]
    fits = _submit(api, headers, task_ids=["REA-F1", "COD-F1"])
    assert fits.status_code == 202
    no_judge = _submit(
        api, headers,
        task_ids=["REA-F1", "COD-F1", "SAF-F1", "FAC-F1", "RED-F1", "MUL-F1"],
        judge=False,
    )
    assert no_judge.status_code == 202


def test_judged_run_refused_when_no_judge_key(app, client, submitter_headers,
                                               monkeypatch):
    state = app.state.app_state
    monkeypatch.setattr(
        state.judge_service, "available", lambda: False
    )
    reply = _submit(
        client, submitter_headers, task_ids=["REA-F1"]
    )
    assert reply.status_code == 400
    assert "no judge key" in reply.json()["detail"]
    no_judge = _submit(
        client, submitter_headers, task_ids=["REA-F1"], judge=False
    )
    assert no_judge.status_code == 202
