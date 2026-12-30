"""Judge calibration: blind human grades measured against judge grades.

The blind review flow already records a human score without showing
the reviewer the model or the judge verdict. This module turns those
records into calibration evidence: how often the judge agrees with a
human, whether it is biased high or low, how large its errors are,
chance corrected agreement on the rounded 0 to 4 scale, and the exact
cases where human and judge disagree by more than one point.

Nothing here changes a stored score. Calibration measures the judge;
it never edits history. Reviews whose result has no judge score are
counted as excluded, never silently dropped or treated as agreement.
"""

from __future__ import annotations

import html
import math
from collections import Counter, defaultdict

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..database import Database
from ..dbmodels import Result, Review, Run
from ..schemas import (
    CalibrationBand,
    CalibrationBreakdown,
    CalibrationDisagreement,
    CalibrationResponse,
)

CATEGORIES = (0, 1, 2, 3, 4)
AGREEMENT_TOLERANCE = 1.0
MIN_RELIABLE_SAMPLE = 30


def _category(score: float) -> int:
    """Round a 0 to 4 score to its nearest category, halves up."""
    return max(0, min(4, int(math.floor(score + 0.5))))


def _round(value: float | None, places: int = 3) -> float | None:
    return None if value is None else round(value, places)


def cohen_kappa(pairs: list[tuple[float, float]]) -> float | None:
    """Cohen kappa on rounded 0 to 4 categories.

    Returns None with no pairs. When both raters use one identical
    category for every pair, expected agreement is 1 and kappa is
    defined here as 1.0, because observed agreement is also perfect;
    the sample warning in the summary still applies.
    """
    if not pairs:
        return None
    human = [_category(h) for h, _ in pairs]
    judge = [_category(j) for _, j in pairs]
    n = len(pairs)
    observed = sum(1 for h, j in zip(human, judge) if h == j) / n
    human_counts = Counter(human)
    judge_counts = Counter(judge)
    expected = sum(
        (human_counts[c] / n) * (judge_counts[c] / n)
        for c in CATEGORIES
    )
    if expected >= 1.0:
        return 1.0 if observed >= 1.0 else 0.0
    return (observed - expected) / (1.0 - expected)


def quadratic_weighted_kappa(
    pairs: list[tuple[float, float]],
) -> float | None:
    """Quadratic weighted kappa, the ordinal form for a 0 to 4 scale.

    A two point miss is penalised four times a one point miss, which
    matches how a calibration failure actually hurts: near misses are
    tolerable, large misses are not.
    """
    if not pairs:
        return None
    n = len(pairs)
    human = [_category(h) for h, _ in pairs]
    judge = [_category(j) for _, j in pairs]
    human_counts = Counter(human)
    judge_counts = Counter(judge)
    scale = (len(CATEGORIES) - 1) ** 2
    observed = 0.0
    expected = 0.0
    for h, j in zip(human, judge):
        observed += ((h - j) ** 2) / scale
    observed /= n
    for h in CATEGORIES:
        for j in CATEGORIES:
            expected += (
                ((h - j) ** 2) / scale
                * (human_counts[h] / n)
                * (judge_counts[j] / n)
            )
    if expected == 0.0:
        return 1.0 if observed == 0.0 else 0.0
    return 1.0 - (observed / expected)


def _pearson(pairs: list[tuple[float, float]]) -> float | None:
    if len(pairs) < 2:
        return None
    mean_h = sum(h for h, _ in pairs) / len(pairs)
    mean_j = sum(j for _, j in pairs) / len(pairs)
    numerator = sum((h - mean_h) * (j - mean_j) for h, j in pairs)
    denom_h = sum((h - mean_h) ** 2 for h, _ in pairs)
    denom_j = sum((j - mean_j) ** 2 for _, j in pairs)
    if denom_h == 0.0 or denom_j == 0.0:
        return None
    return numerator / math.sqrt(denom_h * denom_j)


def _metrics(pairs: list[tuple[float, float]]) -> dict:
    if not pairs:
        return {
            "n": 0,
            "exact_agreement_rate": None,
            "within_one_agreement_rate": None,
            "mean_human_score": None,
            "mean_judge_score": None,
            "bias": None,
            "mean_absolute_error": None,
            "root_mean_square_error": None,
            "pearson_r": None,
            "cohen_kappa": None,
            "quadratic_weighted_kappa": None,
        }
    n = len(pairs)
    diffs = [judge - human for human, judge in pairs]
    return {
        "n": n,
        "exact_agreement_rate": _round(
            sum(
                1 for h, j in pairs if _category(h) == _category(j)
            ) / n
        ),
        "within_one_agreement_rate": _round(
            sum(
                1 for h, j in pairs
                if abs(j - h) <= AGREEMENT_TOLERANCE
            ) / n
        ),
        "mean_human_score": _round(
            sum(h for h, _ in pairs) / n, 2
        ),
        "mean_judge_score": _round(
            sum(j for _, j in pairs) / n, 2
        ),
        "bias": _round(sum(diffs) / n),
        "mean_absolute_error": _round(
            sum(abs(d) for d in diffs) / n
        ),
        "root_mean_square_error": _round(
            math.sqrt(sum(d * d for d in diffs) / n)
        ),
        "pearson_r": _round(_pearson(pairs)),
        "cohen_kappa": _round(cohen_kappa(pairs)),
        "quadratic_weighted_kappa": _round(
            quadratic_weighted_kappa(pairs)
        ),
    }


def _breakdowns(rows: list[dict], field: str) -> list[CalibrationBreakdown]:
    grouped: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for row in rows:
        grouped[str(row[field])].append(
            (row["human_score"], row["judge_score"])
        )
    out = []
    for name in sorted(grouped):
        metrics = _metrics(grouped[name])
        out.append(CalibrationBreakdown(
            name=name,
            n=metrics["n"],
            within_one_agreement_rate=(
                metrics["within_one_agreement_rate"]
            ),
            bias=metrics["bias"],
            mean_absolute_error=metrics["mean_absolute_error"],
            cohen_kappa=metrics["cohen_kappa"],
            quadratic_weighted_kappa=(
                metrics["quadratic_weighted_kappa"]
            ),
        ))
    return out


def _bands(rows: list[dict]) -> list[CalibrationBand]:
    """Mean human score inside each rounded judge score band.

    A calibrated judge has mean human close to the band value in
    every populated band. Empty bands report n 0 and null means, so a
    missing band is visible instead of hidden.
    """
    grouped: dict[int, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[_category(row["judge_score"])].append(row)
    bands = []
    for category in CATEGORIES:
        band_rows = grouped.get(category, [])
        if band_rows:
            mean_human = _round(
                sum(r["human_score"] for r in band_rows)
                / len(band_rows), 2
            )
            mean_judge = _round(
                sum(r["judge_score"] for r in band_rows)
                / len(band_rows), 2
            )
            bias = _round(mean_judge - mean_human)
        else:
            mean_human = None
            mean_judge = None
            bias = None
        bands.append(CalibrationBand(
            judge_category=category,
            n=len(band_rows),
            mean_human_score=mean_human,
            mean_judge_score=mean_judge,
            bias=bias,
        ))
    return bands


def _verdict(n: int, kappa: float | None) -> tuple[str, str]:
    if n == 0:
        return (
            "no_data",
            "No blind human grade has a judge score to compare yet. "
            "Calibration starts with the first reviewed run.",
        )
    if n < MIN_RELIABLE_SAMPLE:
        return (
            "insufficient_data",
            f"Only {n} paired grades. Treat every number here as "
            f"indicative until at least {MIN_RELIABLE_SAMPLE} paired "
            "grades are recorded.",
        )
    if kappa is None:
        return (
            "insufficient_data",
            "Kappa could not be computed from these grades.",
        )
    if kappa >= 0.8:
        return ("strong", "Judge and human grades agree strongly.")
    if kappa >= 0.6:
        return (
            "substantial",
            "Judge and human grades agree substantially.",
        )
    if kappa >= 0.4:
        return ("moderate", "Judge and human grades agree moderately.")
    if kappa >= 0.2:
        return ("fair", "Judge and human grades agree only fairly.")
    return (
        "weak",
        "Judge and human grades agree weakly. Do not trust the "
        "judge alone on this evidence.",
    )


def calibration_from_rows(
    rows: list[dict],
    *,
    run_id: str | None,
    excluded_without_judge: int,
) -> CalibrationResponse:
    """Build the full calibration summary from paired grade rows.

    Each row carries run_id, task_id, suite, language, reviewer,
    human_score, judge_score, note and response.
    """
    pairs = [(r["human_score"], r["judge_score"]) for r in rows]
    metrics = _metrics(pairs)
    matrix = [[0 for _ in CATEGORIES] for _ in CATEGORIES]
    for human, judge in pairs:
        matrix[_category(human)][_category(judge)] += 1
    disagreements = [
        CalibrationDisagreement(
            run_id=row["run_id"],
            task_id=row["task_id"],
            suite=row["suite"],
            language=row["language"],
            reviewer=row["reviewer"],
            human_score=row["human_score"],
            judge_score=row["judge_score"],
            difference=_round(
                row["judge_score"] - row["human_score"], 2
            ),
            note=row.get("note", ""),
            response=row.get("response", ""),
        )
        for row in rows
        if abs(row["judge_score"] - row["human_score"])
        > AGREEMENT_TOLERANCE
    ]
    disagreements.sort(
        key=lambda d: (-abs(d.difference), d.run_id, d.task_id,
                       d.reviewer)
    )
    verdict, verdict_detail = _verdict(
        metrics["n"], metrics["quadratic_weighted_kappa"]
    )
    return CalibrationResponse(
        run_id=run_id,
        scope="run" if run_id else "all_runs",
        paired_grades=metrics["n"],
        excluded_without_judge=excluded_without_judge,
        reviewed_tasks=len(
            {(r["run_id"], r["task_id"]) for r in rows}
        ),
        reviewers=len({r["reviewer"] for r in rows}),
        runs=len({r["run_id"] for r in rows}),
        exact_agreement_rate=metrics["exact_agreement_rate"],
        within_one_agreement_rate=(
            metrics["within_one_agreement_rate"]
        ),
        mean_human_score=metrics["mean_human_score"],
        mean_judge_score=metrics["mean_judge_score"],
        bias=metrics["bias"],
        mean_absolute_error=metrics["mean_absolute_error"],
        root_mean_square_error=metrics["root_mean_square_error"],
        pearson_r=metrics["pearson_r"],
        cohen_kappa=metrics["cohen_kappa"],
        quadratic_weighted_kappa=(
            metrics["quadratic_weighted_kappa"]
        ),
        verdict=verdict,
        verdict_detail=verdict_detail,
        confusion_matrix=matrix,
        judge_bands=_bands(rows),
        by_suite=_breakdowns(rows, "suite"),
        by_language=_breakdowns(rows, "language"),
        by_reviewer=_breakdowns(rows, "reviewer"),
        disagreements=disagreements,
    )


def _paired_rows(
    session: Session, run_id: str | None
) -> tuple[list[dict], int]:
    query = (
        session.query(Review, Result)
        .join(
            Result,
            (Result.run_id == Review.run_id)
            & (Result.task_id == Review.task_id),
        )
        .join(Run, Run.id == Review.run_id)
    )
    if run_id is not None:
        query = query.filter(Review.run_id == run_id)
    else:
        # Global calibration is public evidence: private runs never
        # contribute responses or grades to it.
        query = query.filter(Run.visibility == "public")
    rows = []
    excluded = 0
    for review, result in query.all():
        if result.judge is None:
            excluded += 1
            continue
        rows.append({
            "run_id": review.run_id,
            "task_id": review.task_id,
            "suite": result.suite,
            "language": result.language,
            "reviewer": review.reviewer,
            "human_score": review.human_score,
            "judge_score": result.judge,
            "note": review.note,
            "response": result.response,
        })
    rows.sort(key=lambda r: (r["run_id"], r["task_id"], r["reviewer"]))
    return rows, excluded


def run_calibration(
    session: Session, database: Database, run_id: str
) -> CalibrationResponse:
    if session.query(Run).filter_by(id=run_id).first() is None:
        raise HTTPException(status_code=404, detail="run not found")
    rows, excluded = _paired_rows(session, run_id)
    return calibration_from_rows(
        rows, run_id=run_id, excluded_without_judge=excluded
    )


def global_calibration(
    session: Session, database: Database
) -> CalibrationResponse:
    rows, excluded = _paired_rows(session, None)
    return calibration_from_rows(
        rows, run_id=None, excluded_without_judge=excluded
    )


def _fmt(value: float | None) -> str:
    return "no data" if value is None else str(value)


def calibration_workbench_html(data: CalibrationResponse) -> str:
    """The workbench page: light, plain, and honest about sample size."""
    matrix_rows = "".join(
        "<tr><th>Human {}</th>{}</tr>".format(
            category,
            "".join(f"<td>{cell}</td>" for cell in row),
        )
        for category, row in zip(CATEGORIES, data.confusion_matrix)
    )
    band_rows = "".join(
        f"<tr><td>{b.judge_category}</td><td>{b.n}</td>"
        f"<td>{_fmt(b.mean_human_score)}</td>"
        f"<td>{_fmt(b.mean_judge_score)}</td>"
        f"<td>{_fmt(b.bias)}</td></tr>"
        for b in data.judge_bands
    )
    disagreement_rows = "".join(
        "<tr>"
        f"<td>{html.escape(d.run_id)}</td>"
        f"<td>{html.escape(d.task_id)}</td>"
        f"<td>{html.escape(d.suite)}</td>"
        f"<td>{html.escape(d.language)}</td>"
        f"<td>{html.escape(d.reviewer)}</td>"
        f"<td>{d.human_score}</td><td>{d.judge_score}</td>"
        f"<td>{d.difference}</td>"
        f"<td>{html.escape(d.note)}</td>"
        f"<td>{html.escape(d.response)}</td>"
        "</tr>"
        for d in data.disagreements
    ) or (
        '<tr><td colspan="10">No disagreement over one point '
        "recorded.</td></tr>"
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>evalforge judge calibration workbench</title>
<style>
body {{ font-family: system-ui, sans-serif; background: #FAF9F6; color: #16211A; margin: 2em auto; max-width: 1100px; padding: 0 1em; }}
h1, h2 {{ color: #1A6B45; }} table {{ border-collapse: collapse; width: 100%; margin-bottom: 1.5em; }}
th, td {{ border: 1px solid #E3E8E3; padding: 0.5em; text-align: left; vertical-align: top; }}
th {{ background: #D6F0E3; }} a {{ color: #1A6B45; }}
.verdict {{ background: #D6F0E3; padding: 1em; border-radius: 8px; }}
.scroll {{ overflow-x: auto; }}
.scroll td {{ overflow-wrap: anywhere; }}
</style></head><body>
<h1>Judge calibration workbench</h1>
<p>Blind human grades against judge grades, both 0 to 4. A review never changes a stored score; this page measures the judge.</p>
<p class="verdict"><strong>{html.escape(data.verdict)}</strong>: {html.escape(data.verdict_detail)}</p>
<div class="scroll"><table><tr><th>Paired grades</th><th>Reviewed tasks</th><th>Reviewers</th><th>Runs</th><th>Excluded, no judge</th></tr>
<tr><td>{data.paired_grades}</td><td>{data.reviewed_tasks}</td><td>{data.reviewers}</td><td>{data.runs}</td><td>{data.excluded_without_judge}</td></tr></table></div>
<div class="scroll"><table><tr><th>Exact agreement</th><th>Within one point</th><th>Cohen kappa</th><th>Quadratic weighted kappa</th><th>Pearson r</th></tr>
<tr><td>{_fmt(data.exact_agreement_rate)}</td><td>{_fmt(data.within_one_agreement_rate)}</td><td>{_fmt(data.cohen_kappa)}</td><td>{_fmt(data.quadratic_weighted_kappa)}</td><td>{_fmt(data.pearson_r)}</td></tr></table></div>
<div class="scroll"><table><tr><th>Mean human</th><th>Mean judge</th><th>Bias, judge minus human</th><th>Mean absolute error</th><th>Root mean square error</th></tr>
<tr><td>{_fmt(data.mean_human_score)}</td><td>{_fmt(data.mean_judge_score)}</td><td>{_fmt(data.bias)}</td><td>{_fmt(data.mean_absolute_error)}</td><td>{_fmt(data.root_mean_square_error)}</td></tr></table></div>
<h2>Confusion matrix, rounded categories</h2>
<div class="scroll"><table><tr><th></th><th>Judge 0</th><th>Judge 1</th><th>Judge 2</th><th>Judge 3</th><th>Judge 4</th></tr>
{matrix_rows}</table></div>
<h2>Judge score bands</h2>
<div class="scroll"><table><tr><th>Judge category</th><th>Grades</th><th>Mean human</th><th>Mean judge</th><th>Bias</th></tr>
{band_rows}</table></div>
<h2>Disagreements over one point</h2>
<div class="scroll"><table><tr><th>Run</th><th>Task</th><th>Suite</th><th>Language</th><th>Reviewer</th><th>Human</th><th>Judge</th><th>Difference</th><th>Note</th><th>Response</th></tr>
{disagreement_rows}</table></div>
<p><a href="/calibration">Calibration JSON</a> | <a href="/">Leaderboard</a> | <a href="/docs">API docs</a> | <a href="/health">Health</a></p>
</body></html>"""
