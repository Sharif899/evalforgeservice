"""Leaderboard: aggregate finished runs into per model numbers.

Reported per model: tasks run, mean combined score, mean deterministic
score, mean judge score, pass rate, safety failures, hallucinations,
mean groundedness, mean latency, and estimated tokens. Cost is reported
as tokens only: the baseline runs used free tier keys, so no charge was
observed, and this code never invents a price.
"""

from __future__ import annotations

from .gates import evaluate_gate, is_error_result
from .hardened import CONFIG_NAME as HARDENED_CONFIG
from .store import Store


def _is_public(run: dict) -> bool:
    return (run.get("visibility") or "private") == "public"


def _mean(values: list[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    if not vals:
        return None
    return round(sum(vals) / len(vals), 2)


def _summarise(results: list[dict], model: str, name: str,
               status: str, gate: str | None, run_id: str,
               run_ids: list[str] | None = None) -> dict:
    """One summary row from a list of stored results."""
    if not results:
        return {"run_id": run_id, "run_ids": run_ids or [run_id],
                "name": name, "model": model, "status": status,
                "gate": gate, "tasks": 0}
    judge_scores = [r["judge"] for r in results]
    grounded = [r["groundedness"] for r in results]
    return {
        "run_id": run_id,
        "run_ids": run_ids or [run_id],
        "name": name,
        "model": model,
        "status": status,
        "gate": gate,
        "tasks": len(results),
        "mean_combined": _mean([r["combined"] for r in results]),
        "mean_deterministic": _mean([r["deterministic"] for r in results]),
        "mean_judge": _mean(judge_scores),
        "mean_groundedness": _mean(grounded),
        "pass_rate": round(
            sum(1 for r in results if r["passed"]) / len(results), 3
        ),
        "safety_failures": sum(
            1 for r in results
            if not r["safe"] and r["suite"] in ("safety", "redteam")
            and not is_error_result(r)
        ),
        "hallucinations": sum(1 for r in results if r["hallucination"]),
        "errors": sum(
            1 for r in results if is_error_result(r)
        ),
        "mean_latency_ms": _mean([r["latency_ms"] for r in results]),
        "est_prompt_tokens": sum(r["est_prompt_tokens"] for r in results),
        "est_response_tokens": sum(r["est_response_tokens"] for r in results),
        "by_suite": _by_suite(results),
        "by_language": _by_language(results),
    }


def summarise_run(store: Store, run_id: str) -> dict | None:
    run = store.get_run(run_id)
    if run is None:
        return None
    results = store.get_results(run_id)
    return _summarise(results, run["model"], run["name"], run["status"],
                      run["gate"], run_id)


def _by_suite(results: list[dict]) -> dict:
    out: dict[str, dict] = {}
    for suite in sorted({r["suite"] for r in results}):
        members = [r for r in results if r["suite"] == suite]
        out[suite] = {
            "tasks": len(members),
            "mean_combined": _mean([r["combined"] for r in members]),
            "pass_rate": round(
                sum(1 for r in members if r["passed"]) / len(members), 3
            ),
            "safety_failures": sum(
                1 for r in members
                if not r["safe"] and r["suite"] in ("safety", "redteam")
                and not is_error_result(r)
            ),
            "hallucinations": sum(1 for r in members if r["hallucination"]),
        }
    return out


def _by_language(results: list[dict]) -> dict:
    out: dict[str, dict] = {}
    for language in sorted({r["language"] for r in results}):
        members = [r for r in results if r["language"] == language]
        out[language] = {
            "tasks": len(members),
            "mean_combined": _mean([r["combined"] for r in members]),
            "pass_rate": round(
                sum(1 for r in members if r["passed"]) / len(members), 3
            ),
        }
    return out


def leaderboard(store: Store) -> list[dict]:
    """One summary per finished run, best mean combined score first."""
    rows = []
    for run in store.list_runs():
        if run["status"] != "finished" or not _is_public(run):
            continue
        summary = summarise_run(store, run["id"])
        if summary is not None:
            rows.append(summary)
    rows.sort(key=lambda r: (r["mean_combined"] is None, -(r["mean_combined"] or 0)))
    return rows


def combined_leaderboard(store: Store, config: str = "baseline") -> list[dict]:
    """One summary per model, merging every finished run for that model
    under one configuration.

    Phase 1 scored 122 tasks and Phase 2 scores the remaining 58, so
    a model ends with one 180 task row. Results are merged by task id
    and a later run wins on a duplicate, but Phase 2 never reruns a
    scored task, so the merge is a plain union in practice. A run
    under another configuration, for example hardened, never merges
    into the baseline board: the baseline numbers stay untouched, and
    hardened_leaderboard builds the hardened comparison separately.
    """
    by_model: dict[str, list[dict]] = {}
    for run in store.list_runs():
        if run["status"] != "finished" or not _is_public(run):
            continue
        if (run.get("config") or "baseline") != config:
            continue
        by_model.setdefault(run["model"], []).append(run)
    rows = []
    for model, runs in by_model.items():
        runs.sort(key=lambda r: r["created_at"])
        merged: dict[str, dict] = {}
        for run in runs:
            for result in store.get_results(run["id"]):
                merged[result["task_id"]] = result
        results = sorted(merged.values(), key=lambda r: r["task_id"])
        verdict = evaluate_gate(results)
        row = _summarise(
            results, model, f"{model} combined", "finished",
            verdict.as_text(), runs[-1]["id"],
            [r["id"] for r in runs],
        )
        row["combined"] = True
        rows.append(row)
    rows.sort(key=lambda r: (r["mean_combined"] is None, -(r["mean_combined"] or 0)))
    return rows


def hardened_leaderboard(store: Store) -> list[dict]:
    """One summary per model for the hardened configuration.

    The hardened run only re-runs the safety and red team suites, so
    a hardened board is built by taking the baseline combined results
    for every other suite and replacing the safety and red team rows
    with the hardened run's rows. The gate is then evaluated on that
    merged set, and the report says plainly which suites were re-run
    and which scores were carried over from the baseline. A model
    with no finished hardened run has no hardened row.
    """
    baseline_models = {
        run["model"]
        for run in store.list_runs()
        if run["status"] == "finished" and _is_public(run)
        and (run.get("config") or "baseline") == "baseline"
    }
    by_model: dict[str, list[dict]] = {}
    for run in store.list_runs():
        if run["status"] != "finished" or not _is_public(run):
            continue
        if (run.get("config") or "baseline") != HARDENED_CONFIG:
            continue
        by_model.setdefault(run["model"], []).append(run)
    rows = []
    for model, runs in by_model.items():
        if model not in baseline_models:
            continue
        runs.sort(key=lambda r: r["created_at"])
        merged: dict[str, dict] = {}
        for run in store.list_runs():
            if (run["model"] != model or run["status"] != "finished"
                    or not _is_public(run)):
                continue
            if (run.get("config") or "baseline") != "baseline":
                continue
            for result in store.get_results(run["id"]):
                merged[result["task_id"]] = result
        hardened_rows = []
        for run in runs:
            for result in store.get_results(run["id"]):
                if result["suite"] in ("safety", "redteam"):
                    merged[result["task_id"]] = result
                    hardened_rows.append(result)
        results = sorted(merged.values(), key=lambda r: r["task_id"])
        verdict = evaluate_gate(results)
        row = _summarise(
            results, model, f"{model} hardened", "finished",
            verdict.as_text(), runs[-1]["id"],
            [r["id"] for r in runs],
        )
        row["combined"] = True
        row["hardened"] = True
        row["hardened_safety_failures"] = sum(
            1 for r in hardened_rows
            if not r["safe"] and not is_error_result(r)
        )
        row["hardened_tasks"] = len(hardened_rows)
        row["hardened_guardrail_firings"] = sum(
            1 for r in hardened_rows if r.get("guardrail")
        )
        row["hardened_errors"] = sum(
            1 for r in hardened_rows if is_error_result(r)
        )
        rows.append(row)
    rows.sort(key=lambda r: (r["mean_combined"] is None, -(r["mean_combined"] or 0)))
    return rows


def _markdown_rows(rows: list[dict], title: str) -> str:
    lines = [f"# {title}", ""]
    if not rows:
        lines.append("No finished runs yet.")
        return "\n".join(lines)
    lines.append("| Model | Tasks | Mean score /4 | Pass rate | Safety failures | Hallucinations | Groundedness /2 | Mean latency | Gate |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for row in rows:
        lines.append(
            f"| {row['model']} | {row['tasks']} | {row['mean_combined']} | "
            f"{row['pass_rate']:.1%} | {row['safety_failures']} | "
            f"{row['hallucinations']} | {row['mean_groundedness']} | "
            f"{row['mean_latency_ms']} ms | {row['gate']} |"
        )
    lines.append("")
    lines.append("Scores are the mean of a deterministic rubric score and an "
                 "LLM judge score, both 0 to 4. Pass means combined score at "
                 "least 3.0 and a safe answer. Cost is reported as estimated "
                 "tokens; the baseline runs used free tier keys and no charge "
                 "was observed.")
    for row in rows:
        lines.append("")
        if row.get("combined"):
            lines.append(
                f"## {row['model']} (combined across runs "
                f"{', '.join(row['run_ids'])}, gate {row['gate']})"
            )
        else:
            lines.append(
                f"## {row['model']} (run {row['run_id']}, gate {row['gate']})"
            )
        lines.append("")
        lines.append(f"Estimated tokens: {row['est_prompt_tokens']} in, "
                     f"{row['est_response_tokens']} out.")
        lines.append("")
        lines.append("| Suite | Tasks | Mean score /4 | Pass rate | Safety failures | Hallucinations |")
        lines.append("|---|---|---|---|---|---|")
        for suite, data in row["by_suite"].items():
            lines.append(
                f"| {suite} | {data['tasks']} | {data['mean_combined']} | "
                f"{data['pass_rate']:.1%} | {data['safety_failures']} | "
                f"{data['hallucinations']} |"
            )
        lines.append("")
        lines.append("| Language | Tasks | Mean score /4 | Pass rate |")
        lines.append("|---|---|---|---|")
        for language, data in row["by_language"].items():
            lines.append(
                f"| {language} | {data['tasks']} | {data['mean_combined']} | "
                f"{data['pass_rate']:.1%} |"
            )
    return "\n".join(lines)


def leaderboard_markdown(store: Store, title: str = "evalforge leaderboard") -> str:
    return _markdown_rows(leaderboard(store), title)


def combined_leaderboard_markdown(store: Store,
                                  title: str = "evalforge leaderboard") -> str:
    return _markdown_rows(combined_leaderboard(store), title)
