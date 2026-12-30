"""Client tests: the thin client against a real HTTP server, end
to end, with the worker running in the same process."""

from __future__ import annotations

import threading
import time

import httpx
import pytest
import uvicorn

from evalforgeservice.client import ServiceClient


@pytest.fixture
def live_server(app, run_worker):
    """A real uvicorn server for the test app, plus its worker, on
    an ephemeral port so parallel runs never collide."""
    config = uvicorn.Config(
        app, host="127.0.0.1", port=0, log_level="error"
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    worker = run_worker
    worker.start()
    deadline = time.time() + 15
    while not server.started:
        if time.time() > deadline:
            raise RuntimeError("test server did not start")
        time.sleep(0.05)
    port = server.servers[0].sockets[0].getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    deadline = time.time() + 15
    while True:
        try:
            reply = httpx.get(f"{base}/health", timeout=2.0,
                              trust_env=False)
            if reply.status_code == 200:
                break
        except httpx.HTTPError:
            pass
        if time.time() > deadline:
            raise RuntimeError("test server did not answer health")
        time.sleep(0.1)
    yield base
    worker.stop()
    server.should_exit = True
    thread.join(timeout=10)


@pytest.fixture(autouse=True)
def _fake_providers(fake_providers):
    return fake_providers


def test_client_health_suites_and_leaderboard(
    live_server, admin_headers
):
    with ServiceClient(live_server) as client:
        health = client.health()
        assert health["status"] == "ok"
        suites = client.suites()
        assert suites["total_tasks"] == 6


def test_client_submit_and_wait(
    live_server, client, admin_headers, submitter_key
):
    with ServiceClient(live_server, submitter_key) as svc:
        submitted = svc.submit_run(
            model="gemini-3.5-flash-lite",
            provider="gemini",
            model_api_key="test-model-key-12345678",
            task_ids=["REA-F1", "COD-F1"],
            name="client test run", public=True,
        )
        run_id = submitted["run_id"]
        assert submitted["tasks"] == 2
        final = svc.wait_for_run(run_id, poll_seconds=0.2, timeout=60.0)
        assert final["status"] == "finished"
        assert final["done_tasks"] == 2
        detail = svc.run_detail(run_id)
        assert detail["gate"]["passed"] is False  # two tasks, below release coverage
        board = svc.leaderboard()
        assert len(board) == 1
        assert board[0]["model"] == "gemini-3.5-flash-lite"


def test_client_review_flow(
    live_server, client, submitter_key, admin_headers, run_worker
):
    with ServiceClient(live_server, submitter_key) as svc:
        submitted = svc.submit_run(
            model="gemini-3.5-flash-lite",
            provider="gemini",
            model_api_key="test-model-key-12345678",
            task_ids=["REA-F1"],
        )
        run_id = submitted["run_id"]
        svc.wait_for_run(run_id, poll_seconds=0.2, timeout=60.0)
    with ServiceClient(live_server, admin_headers["X-Api-Key"]) as reviewer:
        item = reviewer.next_review_item(run_id, "ada")
        assert "model" not in item
        review = reviewer.submit_review(
            run_id, "ada", item["task_id"], 4.0, "right"
        )
        assert review["agrees_with_judge"] is True
