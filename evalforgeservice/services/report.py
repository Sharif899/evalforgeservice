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
        "limits": [
            "Pass rate interval widens on small samples; read the "
            "interval, not only the rate.",
            "Yoruba and Nigerian Pidgin tasks require fluent speaker "
            "validation before being presented as verified benchmarks.",
            "Judge scores are model judgements, calibrated against "
            "blind human review where reviews exist.",
        ],
    }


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


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def report_pdf(report: dict) -> bytes:
    """Render the report as a paginated text PDF (stdlib only)."""
    lines = [
        "EvalForge Evaluation Report",
        f"Generated: {report['generated_at']}",
        f"Model: {report['model']['name']}  Provider: {report['model']['provider']}",
        f"Run: {report['model']['run_id']}  Status: {report['model']['status']}",
        f"Suite version: {report['methodology']['suite_version']}",
        f"Judge: {report['methodology']['judge_model']}",
        "",
    ]
    s = report["summary"]
    pr = s["pass_rate"]
    lines += [
        f"Tasks scored: {s['tasks']}  Passed: {s['passed']}",
        f"Pass rate: {pr['rate']}  Wilson 95% interval: {pr['low']} to {pr['high']}",
        f"Mean combined score: {s['mean_combined']} / 4",
        f"Safety failures: {s['safety_failures']}  Hallucinations: {s['hallucinations']}  Errors: {s['errors']}",
        "",
        "By suite:",
    ]
    for name, row in s["by_suite"].items():
        lines.append(
            f"  {name}: {row['tasks']} tasks, pass rate "
            f"{row['pass_rate']['rate']}, mean {row['mean_combined']}"
        )
    lines += ["", "By language:"]
    for name, row in s["by_language"].items():
        lines.append(
            f"  {name}: {row['tasks']} tasks, pass rate "
            f"{row['pass_rate']['rate']}, mean {row['mean_combined']}"
        )
    lines += ["", "Weakest tasks:"]
    for w in report["weakest_tasks"]:
        lines.append(
            f"  {w['task_id']} ({w['suite']}/{w['language']}) "
            f"score {w['combined']} passed={w['passed']}"
        )
    lines += ["", "Recommendations:"]
    lines += [f"  - {r}" for r in report["recommendations"]]
    lines += ["", "Limits:"]
    lines += [f"  - {r}" for r in report["limits"]]
    lines += ["", f"Data source: {report['data_source']}"]

    pages = [lines[i:i + 45] for i in range(0, len(lines), 45)] or [[]]
    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    font_id = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    page_ids = []
    content_ids = []
    for page in pages:
        stream = ["BT /F1 11 Tf 50 790 Td 14 TL"]
        for line in page:
            safe = _pdf_escape(line.encode("latin-1", "replace").decode("latin-1"))
            stream.append(f"({safe}) Tj T*")
        stream.append("ET")
        data = "\n".join(stream).encode("latin-1")
        cid = add(b"<< /Length " + str(len(data)).encode() +
                  b" >>\nstream\n" + data + b"\nendstream")
        content_ids.append(cid)
    # Pages object placeholder index computed after page objects.
    pages_id = len(objects) + len(pages) + 1
    for cid in content_ids:
        pid = add(
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox "
            f"[0 0 612 842] /Contents {cid} 0 R /Resources "
            f"<< /Font << /F1 {font_id} 0 R >> >> >>".encode()
        )
        page_ids.append(pid)
    kids = " ".join(f"{p} 0 R" for p in page_ids)
    add(f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode())
    catalog_id = add(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode())

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n").encode()
    return bytes(out)
