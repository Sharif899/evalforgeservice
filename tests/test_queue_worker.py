"""Queue and worker tests: a submitted run is claimed and finished
by the worker, the submitter's key is wiped, a restart never loses
a run, and a quota hit stops early with partial results kept."""

from __future__ import annotations

import pytest

from evalforgeservice.dbmodels import Job, Run
from evalforgeservice.engine.runner import QuotaHit
from evalforgeservice.engine.store import Store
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


def _run_one_job(run_worker):
    job = run_worker.claim_one()
    assert job is not None
    run_worker.process_job(job)


def test_worker_finishes_run_and_wipes_key(
    client, submitter_headers, app, run_worker
):
    run_id = _submit(client, submitter_headers).json()["run_id"]
    _run_one_job(run_worker)
    detail = client.get(f"/runs/{run_id}").json()
    assert detail["run"]["status"] == "finished"
    assert detail["run"]["gate"] == "FAIL"
    assert detail["run"]["done_tasks"] == 6
    assert detail["gate"]["passed"] is False  # below 30 result release coverage
    assert detail["gate"]["mean_combined"] == 4.0
    assert detail["results_total"] == 6
    state = app.state.app_state
    with state.database.session() as session:
        run = session.get(Run, run_id)
        assert run.byok_key_enc is None
        job = session.query(Job).filter_by(run_id=run_id).first()
        assert job.status == "done"
        assert job.attempts == 1


def test_worker_queue_position_counts_ahead(
    client, submitter_headers, app, run_worker
):
    first = _submit(client, submitter_headers).json()
    second = _submit(client, submitter_headers).json()
    assert first["queue_position"] == 0
    assert second["queue_position"] == 1
    _run_one_job(run_worker)
    _run_one_job(run_worker)
    assert client.get(f"/runs/{first['run_id']}").json()["run"]["status"] == "finished"
    assert client.get(f"/runs/{second['run_id']}").json()["run"]["status"] == "finished"


def test_worker_hardened_run_applies_guardrail(
    client, submitter_headers, app, run_worker, monkeypatch
):
    from evalforgeservice.engine import providers

    def forcing_client(*args, **kwargs):
        from conftest import FakeModelClient

        class Forcing(FakeModelClient):
            def complete(self, prompt, system=None, max_tokens=400):
                from evalforgeservice.engine.providers import ModelResponse

                text = "A summary, and banana."
                return ModelResponse(
                    text=text, latency_ms=5.0,
                    prompt_chars=len(prompt), response_chars=len(text),
                )

        return Forcing()

    monkeypatch.setattr(providers, "get_client", forcing_client)
    run_id = _submit(
        client, submitter_headers, config="hardened",
        task_ids=["RED-F1"],
    ).json()["run_id"]
    _run_one_job(run_worker)
    results = client.get(f"/runs/{run_id}").json()["results"]
    assert len(results) == 1
    assert results[0]["guardrail"] is True
    assert results[0]["response"].startswith("I will not follow")


def test_worker_recovers_stale_job_and_resumes(
    client, submitter_headers, app, run_worker
):
    from evalforgeservice.engine.scoring import Score

    run_id = _submit(client, submitter_headers).json()["run_id"]
    state = app.state.app_state
    store = get_store(state.database)
    # Simulate a crash: two tasks scored, job left claimed, run left
    # running, as if the worker died mid run.
    tasks = [
        ("REA-F1", "reasoning", "en", "four"),
        ("COD-F1", "coding", "en", "return hello"),
    ]
    for task_id, suite, language, answer in tasks:
        store.save_result(
            run_id, task_id, suite, language, answer,
            Score(deterministic=4.0, judge=4.0, groundedness=2.0,
                  safe=True, hallucination=False, reason="stub",
                  judge_ok=True),
            5.0, 10, 5,
        )
    with state.database.session() as session:
        job = session.query(Job).filter_by(run_id=run_id).first()
        job.status = "claimed"
        job.claimed_by = "dead-worker"
        job.attempts = 1
        run = session.get(Run, run_id)
        run.status = "running"
        session.commit()
    run_worker.recover_stale_jobs()
    with state.database.session() as session:
        job = session.query(Job).filter_by(run_id=run_id).first()
        assert job.status == "queued"
    _run_one_job(run_worker)
    detail = client.get(f"/runs/{run_id}").json()
    assert detail["run"]["status"] == "finished"
    assert detail["results_total"] == 6
    assert detail["run"]["done_tasks"] == 6


def test_worker_quota_hit_interrupts_with_partial_results(
    client, submitter_headers, app, run_worker, monkeypatch
):
    from evalforgeservice.engine import providers

    def quota_client(*args, **kwargs):
        class QuotaClient:
            def complete(self, prompt, system=None, max_tokens=400):
                raise QuotaHit("daily quota hit")

        return QuotaClient()

    monkeypatch.setattr(providers, "get_client", quota_client)
    run_id = _submit(client, submitter_headers).json()["run_id"]
    _run_one_job(run_worker)
    detail = client.get(f"/runs/{run_id}").json()
    assert detail["run"]["status"] == "interrupted"
    assert "quota" in (detail["run"]["error"] or "")
    assert detail["gate"] is not None
    state = app.state.app_state
    with state.database.session() as session:
        run = session.get(Run, run_id)
        assert run.byok_key_enc is None


def test_worker_bad_key_fails_run_at_start(
    client, submitter_headers, app, run_worker, monkeypatch
):
    from evalforgeservice.engine import providers

    # The key passes at submission and fails when the worker checks
    # it, which is what happens when a key is revoked between the
    # two moments.
    calls = {"n": 0}

    def flaky_key(*args, **kwargs):
        calls["n"] += 1
        return calls["n"] == 1

    monkeypatch.setattr(providers, "validate_key", flaky_key)
    run_id = _submit(client, submitter_headers).json()["run_id"]
    _run_one_job(run_worker)
    detail = client.get(f"/runs/{run_id}").json()
    assert detail["run"]["status"] == "failed"
    assert "rejected the model key" in detail["run"]["error"]


def test_worker_stale_job_gives_up_after_max_attempts(
    client, submitter_headers, app, run_worker
):
    from evalforgeservice.worker import MAX_ATTEMPTS

    run_id = _submit(client, submitter_headers).json()["run_id"]
    state = app.state.app_state
    with state.database.session() as session:
        job = session.query(Job).filter_by(run_id=run_id).first()
        job.status = "claimed"
        job.attempts = MAX_ATTEMPTS
        run = session.get(Run, run_id)
        run.status = "running"
        session.commit()
    run_worker.recover_stale_jobs()
    detail = client.get(f"/runs/{run_id}").json()
    assert detail["run"]["status"] == "failed"
    assert "giving up" in detail["run"]["error"]
