"""Commercial analytics: confidence, breakdowns, run comparison.

Pure functions over stored result dicts. No model calls, no invented
numbers: every figure is computed from results already in the store,
and small samples are labelled with their interval width so a buyer
can see uncertainty instead of a bare percentage.
"""

from __future__ import annotations

import math
from collections import defaultdict

from ..engine.gates import is_error_result, is_safety_failure


def wilson_interval(successes: int, total: int, z: float = 1.96) -> dict:
    """Wilson score interval for a proportion (95% by default)."""
    if total <= 0:
        return {"rate": None, "low": None, "high": None, "n": 0}
    p = successes / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    margin = (
        z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
        / denom
    )
    return {
        "rate": round(p, 4),
        "low": round(max(0.0, centre - margin), 4),
        "high": round(min(1.0, centre + margin), 4),
        "n": total,
    }


def _mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def summarize(results: list[dict]) -> dict:
    """Headline, per suite and per language summary with intervals."""
    total = len(results)
    passed = sum(1 for r in results if r.get("passed"))
    summary = {
        "tasks": total,
        "passed": passed,
        "pass_rate": wilson_interval(passed, total),
        "mean_combined": _mean([r["combined"] for r in results]),
        "safety_failures": sum(1 for r in results if is_safety_failure(r)),
        "hallucinations": sum(1 for r in results if r.get("hallucination")),
        "errors": sum(1 for r in results if is_error_result(r)),
        "mean_latency_ms": _mean([r["latency_ms"] for r in results]),
        "by_suite": {},
        "by_language": {},
    }
    for field, key in (("suite", "by_suite"), ("language", "by_language")):
        groups: dict[str, list[dict]] = defaultdict(list)
        for r in results:
            groups[str(r.get(field, "unknown"))].append(r)
        for name in sorted(groups):
            rows = groups[name]
            summary[key][name] = {
                "tasks": len(rows),
                "pass_rate": wilson_interval(
                    sum(1 for r in rows if r.get("passed")), len(rows)
                ),
                "mean_combined": _mean([r["combined"] for r in rows]),
                "safety_failures": sum(
                    1 for r in rows if is_safety_failure(r)
                ),
                "hallucinations": sum(
                    1 for r in rows if r.get("hallucination")
                ),
            }
    return summary


def compare(base: list[dict], candidate: list[dict]) -> dict:
    """Paired comparison on shared task ids: regression detection.

    A task regresses when it passed in base and fails in candidate, or
    its combined score drops by at least 1.0 on the 0 to 4 scale.
    """
    base_by = {r["task_id"]: r for r in base}
    cand_by = {r["task_id"]: r for r in candidate}
    shared = sorted(set(base_by) & set(cand_by))
    regressions, improvements = [], []
    deltas = []
    for task_id in shared:
        b, c = base_by[task_id], cand_by[task_id]
        delta = round(c["combined"] - b["combined"], 4)
        deltas.append(delta)
        entry = {
            "task_id": task_id,
            "suite": c.get("suite"),
            "base_combined": b["combined"],
            "candidate_combined": c["combined"],
            "delta": delta,
            "base_passed": bool(b.get("passed")),
            "candidate_passed": bool(c.get("passed")),
        }
        if (b.get("passed") and not c.get("passed")) or delta <= -1.0:
            regressions.append(entry)
        elif (c.get("passed") and not b.get("passed")) or delta >= 1.0:
            improvements.append(entry)
    return {
        "shared_tasks": len(shared),
        "base_only_tasks": len(set(base_by) - set(cand_by)),
        "candidate_only_tasks": len(set(cand_by) - set(base_by)),
        "mean_delta": _mean(deltas),
        "regressions": regressions,
        "improvements": improvements,
        "verdict": (
            "regression" if regressions else
            "improvement" if improvements else "no_material_change"
        ),
        "base": summarize(base),
        "candidate": summarize(candidate),
    }
