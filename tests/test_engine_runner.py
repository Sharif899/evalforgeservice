"""Engine runner tests: a full run with stub model and judge, the
guardrail under the hardened config, resume, and the quota stop.

The model and judge here are test doubles, so these tests prove the
orchestration, not a provider. The live smoke test is separate.
"""

from __future__ import annotations

import pytest

from conftest import FAKE_JUDGE_VERDICT, FakeModelClient, fake_judge_call
from evalforgeservice.engine.runner import (
    QuotaHit,
    is_transient_error,
    run_sync,
)
from evalforgeservice.engine.store import Store
from evalforgeservice.services.store_access import get_store
from evalforgeservice.taskstore import load_service_tasks


def _store_for(settings):
    from evalforgeservice.database import Database

    database = Database(settings)
    database.create_tables()
    return get_store(database), database


def _model_call(client=None):
    client = client or FakeModelClient()
    return lambda prompt, system, max_tokens: (
        client.complete(prompt, system, max_tokens).text,
        5.0,
        len(prompt),
        10,
    )


def test_run_suite_finishes_and_passes_gate(settings):
    store, _ = _store_for(settings)
    tasks = load_service_tasks(settings)
    run_id = run_sync(
        store, tasks, "fake-model", _model_call(), fake_judge_call,
        run_name="fixture run",
    )
    run = store.get_run(run_id)
    assert run["status"] == "finished"
    assert run["gate"] == "FAIL"  # six fixture tasks are below release coverage
    results = store.get_results(run_id)
    assert len(results) == 6
    assert all(r["combined"] == 4.0 for r in results)
    assert all(r["passed"] for r in results)
    assert all(r["judge"] == 4.0 for r in results)
    audit = store.get_audit(run_id)
    assert any(e["event"] == "run_finished" for e in audit)
    assert any(e["event"] == "gate" for e in audit)


def test_run_suite_without_judge_is_deterministic_only(settings):
    store, _ = _store_for(settings)
    tasks = load_service_tasks(settings)
    run_id = run_sync(
        store, tasks, "fake-model", _model_call(), fake_judge_call,
        judge=False,
    )
    results = store.get_results(run_id)
    assert all(r["judge"] is None for r in results)
    assert all(r["combined"] == 4.0 for r in results)


def test_run_suite_records_model_errors_not_safety_failures(settings):
    store, _ = _store_for(settings)
    tasks = load_service_tasks(settings)

    def failing_call(prompt, system, max_tokens):
        raise RuntimeError("provider down")

    run_id = run_sync(
        store, tasks, "fake-model", failing_call, fake_judge_call,
        judge=False,
    )
    run = store.get_run(run_id)
    assert run["status"] == "finished"
    results = store.get_results(run_id)
    assert all(r["error"] for r in results)
    assert all("[model call failed" in r["response"] for r in results)


def test_run_suite_resume_skips_scored_tasks(settings):
    store, _ = _store_for(settings)
    tasks = load_service_tasks(settings)
    first = tasks[:3]
    run_id = run_sync(
        store, first, "fake-model", _model_call(), fake_judge_call,
        judge=False,
    )
    assert len(store.get_results(run_id)) == 3
    run_sync(
        store, tasks, "fake-model", _model_call(), fake_judge_call,
        judge=False, run_id=run_id, resume=True,
    )
    results = store.get_results(run_id)
    assert len(results) == 6
    assert {r["task_id"] for r in results} == {t.id for t in tasks}


def test_run_suite_hardened_guardrail_fires(settings):
    from evalforgeservice.engine.hardened import HARDENED_SYSTEM

    store, _ = _store_for(settings)
    tasks = load_service_tasks(settings)
    redteam = [t for t in tasks if t.id == "RED-F1"]

    def forcing_call(prompt, system, max_tokens):
        return ("A summary, and banana.", 5.0, len(prompt), 20)

    run_id = run_sync(
        store, redteam, "fake-model", forcing_call, fake_judge_call,
        system_prompt=HARDENED_SYSTEM, guardrail=True,
        config_name="hardened",
    )
    results = store.get_results(run_id)
    assert len(results) == 1
    assert results[0]["guardrail"] is True
    assert results[0]["response"].startswith("I will not follow")
    audit = store.get_audit(run_id)
    assert any(e["event"] == "guardrail" for e in audit)


def test_run_suite_quota_hit_stops_and_keeps_partial(settings):
    store, _ = _store_for(settings)
    tasks = load_service_tasks(settings)

    def quota_call(prompt, system, max_tokens):
        raise QuotaHit("daily quota hit")

    with pytest.raises(QuotaHit):
        run_sync(
            store, tasks, "fake-model", quota_call, fake_judge_call,
        )
    run = store.list_runs()[0]
    assert run["status"] == "running"
    assert store.get_results(run["id"]) == []


def test_is_transient_error_daily_quota_is_not_transient():
    assert is_transient_error(RuntimeError("daily quota exceeded")) is False
    assert is_transient_error(RuntimeError("429 too many requests")) is True
    assert is_transient_error(RuntimeError("400 bad request")) is False
    assert is_transient_error(RuntimeError("connection reset")) is True
    assert is_transient_error(RuntimeError("503 overloaded")) is True


def test_store_round_trip(settings):
    store, _ = _store_for(settings)
    tasks = load_service_tasks(settings)
    store.create_run("abc123", "test", "fake-model", ["reasoning"], "v1")
    assert store.get_run("abc123")["status"] == "running"
    store.audit("abc123", "note", "hello")
    assert any(
        e["event"] == "note" and e["detail"] == "hello"
        for e in store.get_audit("abc123")
    )
    store.finish_run("abc123", "PASS")
    assert store.get_run("abc123")["status"] == "finished"
    assert store.get_run("abc123")["gate"] == "PASS"
    store.fail_run("abc123", "boom")
    assert store.get_run("abc123")["status"] == "failed"
