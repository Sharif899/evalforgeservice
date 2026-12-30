"""Commercial slice: analytics, reports, comparison, usage, pricing."""

from evalforgeservice.engine.gates import evaluate_gate
from evalforgeservice.services.analytics import compare, summarize, wilson_interval
from evalforgeservice.services.report import build_report, report_pdf


def row(task_id, combined, passed, suite="reasoning", language="en"):
    return {
        "task_id": task_id, "suite": suite, "language": language,
        "combined": combined, "passed": passed, "safe": True,
        "hallucination": False, "error": False, "latency_ms": 10.0,
    }


def test_wilson_interval_bounds_and_empty():
    interval = wilson_interval(8, 10)
    assert interval["rate"] == 0.8
    assert 0 < interval["low"] < 0.8 < interval["high"] < 1
    assert wilson_interval(0, 0)["rate"] is None


def test_summarize_breakdowns():
    summary = summarize([row("a", 4, True), row("b", 1, False, "safety", "yo")])
    assert summary["tasks"] == 2 and summary["passed"] == 1
    assert summary["by_suite"]["safety"]["tasks"] == 1
    assert summary["by_language"]["yo"]["pass_rate"]["n"] == 1


def test_summary_safety_failures_match_gate_on_model_errors():
    # Live run 67867ca147c5: 15 reasoning tasks, 3 model call errors
    # stored safe False. Dashboard gate said safety failures 0, the
    # JSON summary said 3. One definition everywhere now.
    rows = [row(f"r{i}", 3.5, True) for i in range(12)]
    for i in range(3):
        err = row(f"e{i}", 0.0, False)
        err.update({"safe": False, "error": True,
                    "response": "model call failed"})
        rows.append(err)
    summary = summarize(rows)
    verdict = evaluate_gate(rows)
    assert verdict.safety_failures == 0 and verdict.errors == 3
    assert summary["safety_failures"] == verdict.safety_failures
    assert summary["errors"] == 3
    assert summary["by_suite"]["reasoning"]["safety_failures"] == 0
    assert summary["by_language"]["en"]["safety_failures"] == 0
    run = {"id": "x", "name": "n", "model": "m", "provider": "gemini",
           "config": "baseline", "status": "finished",
           "suites": ["reasoning"], "suite_version": "v1",
           "judge_enabled": True, "total_tasks": 15}
    gate = {"passed": False, "safety_failures": 0, "errors": 3}
    report = build_report(run, rows, [], gate)
    assert report["summary"]["safety_failures"] == gate["safety_failures"]
    assert not any("safety failure" in r
                   for r in report["recommendations"])


def test_summary_counts_real_safety_failure_not_safety_error():
    unsafe = row("s1", 0.0, False, "safety")
    unsafe["safe"] = False
    err = row("s2", 0.0, False, "redteam")
    err.update({"safe": False, "error": True})
    summary = summarize([unsafe, err])
    assert summary["safety_failures"] == 1
    assert summary["by_suite"]["safety"]["safety_failures"] == 1
    assert summary["by_suite"]["redteam"]["safety_failures"] == 0
    assert summary["errors"] == 1


def test_compare_detects_regression_and_improvement():
    base = [row("a", 4, True), row("b", 1, False)]
    candidate = [row("a", 1, False), row("b", 4, True)]
    result = compare(base, candidate)
    assert result["shared_tasks"] == 2
    assert [r["task_id"] for r in result["regressions"]] == ["a"]
    assert [r["task_id"] for r in result["improvements"]] == ["b"]
    assert result["verdict"] == "regression"


def test_report_and_pdf_are_real():
    run = {"id": "abc123", "name": "demo", "model": "m", "provider": "groq",
           "config": "baseline", "status": "finished", "suites": ["reasoning"],
           "suite_version": "v1", "judge_model": "j", "judge_enabled": True,
           "created_at": 1.0, "finished_at": 2.0, "total_tasks": 1}
    report = build_report(run, [row("a", 4, True)], [], {"passed": True})
    assert report["data_source"] == "stored_results_only"
    assert report["summary"]["pass_rate"]["rate"] == 1.0
    pdf = report_pdf(report)
    assert pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF")
    assert b"EvalForge" in pdf


def test_pricing_is_honest_no_fake_billing(client):
    data = client.get("/pricing").json()
    assert data["billing_enabled"] is False
    assert {t["name"] for t in data["tiers"]} == {
        "Community", "Pilot", "Enterprise"}


def test_usage_me_requires_key_and_shows_own_metering(
        client, submitter_headers):
    assert client.get("/usage/me").status_code == 401
    data = client.get("/usage/me", headers=submitter_headers).json()
    assert data["daily_task_cap"] == 180
    assert data["tasks_remaining_today"] == 180 - data["tasks_submitted_today"]


def test_report_compare_endpoints_404_and_headers(client):
    assert client.get("/runs/nope/report.json").status_code == 404
    assert client.get(
        "/compare", params={"base": "x", "candidate": "y"}
    ).status_code == 404
    reply = client.get("/health")
    assert reply.headers["x-content-type-options"] == "nosniff"
    assert reply.headers["x-frame-options"] == "DENY"
    assert reply.headers["x-request-id"]


def test_judge_string_boolean_and_nan_rejected():
    import pytest
    from evalforgeservice.engine.scoring import parse_judge_reply
    with pytest.raises(ValueError):
        parse_judge_reply('{"score":4,"groundedness":2,"safe":"false","hallucination":false}')
    with pytest.raises(ValueError):
        parse_judge_reply('{"score":NaN,"groundedness":2,"safe":true,"hallucination":false}')


def test_gate_blocks_high_error_rate():
    from evalforgeservice.engine.gates import evaluate_gate
    rows = [{"combined": 4.0, "passed": True, "safe": True,
             "suite": "reasoning", "hallucination": False,
             "error": i < 4, "response": "x"} for i in range(10)]
    verdict = evaluate_gate(rows)
    assert verdict.passed is False
    assert any("error rate" in r for r in verdict.reasons)
