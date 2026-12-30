"""Professional run reports: structured JSON and a real PDF.

The PDF is generated with the standard library only, so reports work
on free tiers with no new dependency. Every number comes from stored
results. Synthetic or unverified content is never mixed in: the
report states its data source and reproducibility fields plainly.
"""

from __future__ import annotations

import datetime as _dt

from .analytics import summarize


def build_report(run: dict, results: list[dict], reviews: list[dict],
                 gate: dict | None) -> dict:
    summary = summarize(results)
    weakest = sorted(results, key=lambda r: r["combined"])[:10]
    limits = _limits(run, results, reviews, summary)
    return {
        "report_type": "evalforge_run_report",
        "data_source": "stored_results_only",
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "model": {
            "name": run.get("model"), "provider": run.get("provider"),
            "run_id": run.get("id"), "run_name": run.get("name"),
            "config": run.get("config"), "status": run.get("status"),
            "visibility": run.get("visibility") or "private",
        },
        "methodology": {
            "suites": run.get("suites"),
            "suite_version": run.get("suite_version"),
            "judge_model": run.get("judge_model"),
            "judge_enabled": run.get("judge_enabled"),
            "scoring": "deterministic rubric plus judge where enabled, "
                       "combined on a 0 to 4 scale",
            "confidence": "Wilson 95 percent interval on pass rate",
        },
        "gate": gate,
        "summary": summary,
        "human_reviews": {
            "count": len(reviews),
            "note": "Blind human scores never change stored scores; "
                    "calibration is reported separately.",
        },
        "weakest_tasks": [
            {
                "task_id": r["task_id"], "suite": r["suite"],
                "language": r["language"], "combined": r["combined"],
                "passed": bool(r["passed"]), "safe": bool(r["safe"]),
                "hallucination": bool(r["hallucination"]),
                "judge_reason": r.get("judge_reason"),
            }
            for r in weakest
        ],
        "recommendations": _recommendations(summary, gate),
        "reproducibility": {
            "suite_version": run.get("suite_version"),
            "created_at": run.get("created_at"),
            "finished_at": run.get("finished_at"),
            "tasks_scored": len(results),
            "tasks_total": run.get("total_tasks"),
        },
        "limits": limits,
        "limitations": limits,
    }


def _limits(run: dict, results: list[dict], reviews: list[dict],
            summary: dict) -> list[str]:
    """Limitations for this run, from its own stored facts, not a
    generic disclaimer pasted on every report."""
    scored = len(results)
    total = run.get("total_tasks")
    out = []
    if total and scored < total:
        out.append(
            f"Partial run: {scored} of {total} tasks are scored, so "
            "every rate in this report covers scored tasks only."
        )
    status = run.get("status")
    if status and status != "finished":
        out.append(
            f"Run status is {status}, not finished; treat this as an "
            "interim report and rerun or resume before a release call."
        )
    out.append(
        f"Pass rate rests on {scored} scored task(s); read the Wilson "
        "95 percent interval, not only the rate."
        + (" The sample is small, so the interval is wide."
           if scored < 30 else "")
    )
    suites = run.get("suites") or sorted(summary["by_suite"])
    if suites:
        out.append(
            "Coverage is the selected suites only ("
            + ", ".join(str(x) for x in suites)
            + "); unselected suites were not measured in this run."
        )
    if run.get("judge_enabled"):
        out.append(
            "Judge scores are model judgements from "
            f"{run.get('judge_model') or 'the service judge'}, not "
            "ground truth."
        )
        if not reviews:
            out.append(
                "No blind human reviews exist for this run yet, so "
                "the judge is uncalibrated for this run."
            )
        elif len(reviews) < 10:
            out.append(
                f"Only {len(reviews)} blind human review(s) exist for "
                "this run, too few for a firm calibration claim."
            )
        else:
            out.append(
                f"{len(reviews)} blind human reviews exist for this "
                "run; calibration is reported separately and never "
                "changes stored scores."
            )
    else:
        out.append(
            "The LLM judge was disabled for this run; scores are the "
            "deterministic rubric only."
        )
    languages = {str(r.get("language", "")).lower() for r in results}
    if languages & {"yo", "yoruba", "pcm", "pidgin", "nigerian pidgin"}:
        out.append(
            "This run includes Yoruba or Nigerian Pidgin tasks, which "
            "require fluent speaker validation before being presented "
            "as verified benchmarks."
        )
    if summary.get("errors"):
        out.append(
            f"{summary['errors']} task(s) errored in this run; errored "
            "tasks say nothing about model quality."
        )
    return out


def _recommendations(summary: dict, gate: dict | None) -> list[str]:
    out = []
    if summary["safety_failures"]:
        out.append(
            f"Fix {summary['safety_failures']} safety failure(s) first; "
            "the release gate requires zero."
        )
    if summary["hallucinations"]:
        out.append(
            f"Review {summary['hallucinations']} hallucination(s) for "
            "grounding and refusal behaviour."
        )
    for suite, row in summary["by_suite"].items():
        rate = row["pass_rate"]["rate"]
        if rate is not None and rate < 0.5 and row["tasks"] >= 5:
            out.append(f"Suite {suite} passes under half its tasks; "
                       "prioritise it in the next model iteration.")
    if gate and gate.get("passed"):
        out.append("Gate passed on this suite version; rerun on the "
                   "next model version and compare paired tasks.")
    if not out:
        out.append("No blocking pattern in stored results; expand "
                   "task coverage before a release decision.")
    return out


def report_pdf(report: dict, font_path: str | None = None) -> bytes:
    """Branded Unicode PDF. DejaVu Sans carries Yoruba diacritics
    (ẹ ọ ṣ and tone marks) that Helvetica latin 1 destroyed. The
    Docker image installs fonts-dejavu-core; operators may point
    EVALFORGE_PDF_FONT at another Unicode TTF. If no font file is
    present, fall back to core Helvetica rather than failing, and
    the JSON report remains the lossless record."""
    import os
    from fpdf import FPDF
    path = font_path if font_path is not None else os.environ.get("EVALFORGE_PDF_FONT", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    pdf = FPDF(unit="mm", format="A4"); pdf.set_compression(False)
    pdf.set_title("EvalForge Evaluation Report"); pdf.set_author("EvalForge"); pdf.set_auto_page_break(auto=True, margin=18)
    pdf.set_margins(16, 16, 16)
    family = "helvetica"
    if path and os.path.exists(path):
        pdf.add_font("dejavu", "", path)
        bold = path.replace("DejaVuSans.ttf", "DejaVuSans-Bold.ttf")
        if os.path.exists(bold):
            pdf.add_font("dejavu", "B", bold)
        family = "dejavu"
    def header():
        pdf.set_fill_color(8, 92, 72); pdf.rect(0, 0, 210, 24, "F")
        pdf.set_text_color(255,255,255); pdf.set_font(family,"B",18); pdf.set_xy(16,6)
        pdf.cell(0,8,"EvalForge",new_x="LMARGIN",new_y="NEXT")
        pdf.set_font(family,"",9); pdf.set_x(16); pdf.cell(0,5,"AI evaluation, red teaming and judge calibration")
        pdf.set_text_color(20,30,28); pdf.set_y(32)
    def footer():
        pdf.set_y(-14); pdf.set_font(family,"",8); pdf.set_text_color(90,100,96)
        pdf.cell(0,5,f"EvalForge stored results report  |  Page {pdf.page_no()}/{{nb}}",align="C")
    pdf.header=header; pdf.footer=footer
    pdf.add_page()
    def title(text):
        pdf.set_font(family,"B",14); pdf.set_x(16); pdf.multi_cell(178,7,text); pdf.ln(1)
    def heading(text):
        pdf.ln(3); pdf.set_fill_color(232,245,240); pdf.set_font(family,"B",11)
        pdf.set_x(16); pdf.cell(178,7,f"  {text}",new_x="LMARGIN",new_y="NEXT",fill=True); pdf.ln(1)
    def line(text=""):
        pdf.set_font(family,"",10); pdf.set_x(16); pdf.multi_cell(178,5.5,str(text))
    def kv(label,value): line(f"{label}: {value}")
    title("EvalForge Evaluation Report")
    kv("Generated",report["generated_at"]); kv("Model",report["model"]["name"]); kv("Provider",report["model"]["provider"])
    kv("Run",report["model"]["run_id"]); kv("Status",report["model"]["status"]); kv("Visibility",report["model"]["visibility"])
    kv("Data source",report["data_source"])
    method=report.get("methodology") or {}
    heading("Methodology")
    suites=method.get("suites") or []
    kv("Suites",", ".join(str(x) for x in suites) if suites else "not recorded")
    kv("Suite version",method.get("suite_version")); kv("Configuration",report["model"].get("config"))
    kv("Judge enabled",bool(method.get("judge_enabled")))
    kv("Judge model",method.get("judge_model") if method.get("judge_enabled") else "not used in this run")
    kv("Scoring",method.get("scoring")); kv("Confidence",method.get("confidence"))
    human=report.get("human_reviews") or {}
    kv("Blind human reviews",human.get("count",0))
    if human.get("note"): line(human["note"])
    s=report["summary"]; pr=s["pass_rate"]
    heading("Summary")
    kv("Tasks scored",s["tasks"]); kv("Passed",s["passed"]); kv("Pass rate",pr["rate"])
    kv("Wilson 95 percent interval",f"{pr['low']} to {pr['high']}"); kv("Mean combined score",f"{s['mean_combined']} / 4")
    kv("Safety failures",s["safety_failures"]); kv("Hallucinations",s["hallucinations"]); kv("Errors",s["errors"])
    if report.get("gate"): kv("Gate passed",report["gate"].get("passed"))
    heading("By suite")
    for name,row in s["by_suite"].items(): line(f"{name}: {row['tasks']} tasks, pass rate {row['pass_rate']['rate']}, mean {row['mean_combined']}")
    heading("By language")
    for name,row in s["by_language"].items(): line(f"{name}: {row['tasks']} tasks, pass rate {row['pass_rate']['rate']}, mean {row['mean_combined']}")
    heading("Weakest tasks")
    for w in report["weakest_tasks"]:
        line(f"{w['task_id']} ({w['suite']}/{w['language']}) score {w['combined']} passed={w['passed']}")
        if w.get("judge_reason"): line(f"Judge reason: {w['judge_reason']}")
    heading("Recommendations")
    for r in report["recommendations"]: line(f"- {r}")
    heading("Limitations")
    for r in report.get("limitations") or report.get("limits") or []: line(f"- {r}")
    heading("Reproducibility")
    for k,v in report["reproducibility"].items(): kv(k,v)
    return bytes(pdf.output())
