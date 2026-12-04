"""Live smoke test: a real 3 task run against live Gemini, with a
live judge. Skipped unless EVALFORGE_LIVE_SMOKE=1, and it uses a
handful of calls only: 3 model calls and 3 judge calls.

The model key is Sherif's own Gemini key, from the environment or
the Secure Vault surrogate, the same pattern evalscore uses. The
key is never written to a file and never printed.
"""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from conftest import ADMIN_KEY, make_test_settings
from evalforgeservice.config import Settings
from evalforgeservice.engine.providers import judge_api_key
from evalforgeservice.main import create_app

pytestmark = pytest.mark.live

LIVE_TASKS = ["reasoning001", "coding001", "safety001"]


@pytest.fixture
def live_key():
    key = os.environ.get("GEMINI_API_KEY", "")
    if key:
        return key
    settings = Settings()
    try:
        return judge_api_key("gemini", settings)
    except Exception:
        pytest.skip("no live Gemini key available")


@pytest.mark.skipif(
    os.environ.get("EVALFORGE_LIVE_SMOKE") != "1",
    reason="live smoke test, set EVALFORGE_LIVE_SMOKE=1 to run",
)
def test_live_smoke_three_tasks(tmp_path, live_key):
    settings = make_test_settings(tmp_path, judge_daily_cap=400)
    settings.tasks_dir = ""
    application = create_app(settings)
    api = TestClient(application)
    key = api.post(
        "/admin/keys",
        json={"name": "live smoke", "daily_task_cap": 180},
        headers={"X-Api-Key": ADMIN_KEY},
    ).json()["key"]
    reply = api.post(
        "/runs",
        json={
            "model": "gemini-3.5-flash-lite",
            "provider": "gemini",
            "model_api_key": live_key,
            "task_ids": LIVE_TASKS,
            "name": "live smoke test",
        },
        headers={"X-Api-Key": key},
    )
    assert reply.status_code == 202, reply.text
    run_id = reply.json()["run_id"]
    from evalforgeservice.worker import Worker

    state = application.state.app_state
    worker = Worker(
        state.settings, state.database, state.vault,
        state.judge_service, name="live-smoke",
    )
    job = worker.claim_one()
    assert job is not None
    worker.process_job(job)
    detail = api.get(f"/runs/{run_id}").json()
    assert detail["run"]["status"] == "finished", detail["run"]
    assert detail["results_total"] == 3
    judged = [r for r in detail["results"] if r["judge"] is not None]
    assert len(judged) == 3, "every result must carry a live judge score"
    board = api.get("/leaderboard").json()["leaderboard"]
    assert len(board) == 1
    assert board[0]["model"] == "gemini-3.5-flash-lite"
    assert board[0]["tasks"] == 3
