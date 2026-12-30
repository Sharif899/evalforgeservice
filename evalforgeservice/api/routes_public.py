"""Public routes: health, the leaderboard home page, suites, tasks,
and the supported models. No key is needed for any of these: the
benchmark and the board are public by design."""

from __future__ import annotations

import html

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse

from .. import __version__
from ..dbmodels import Job
from ..engine import providers
from ..engine.tasks import list_suites
from ..schemas import HealthResponse, ModelInfo, SuiteInfo, TaskInfo
from ..taskstore import load_service_tasks
from .deps import AppState, get_db, get_settings, get_state

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health(state: AppState = Depends(get_state)):
    with state.database.session() as session:
        queued = session.query(Job).filter_by(status="queued").count()
        judge = state.judge_service.usage()
    worker = "disabled"
    if state.settings.worker_enabled:
        worker = "running" if state.worker_alive() else "stopped"
    database = state.settings.database_url.split(":", 1)[0]
    return HealthResponse(
        status="ok",
        version=__version__,
        database=database,
        worker=worker,
        judge_enabled=state.judge_service.available(),
        judge_remaining_today=judge["remaining"],
        queued_runs=queued,
        mail_configured=state.settings.mail_enabled(),
    )


@router.get("/suites")
def suites(state: AppState = Depends(get_state)):
    tasks = load_service_tasks(state.settings)
    return {
        "suites": [SuiteInfo(**s) for s in list_suites(tasks)],
        "total_tasks": len(tasks),
        "max_tasks_per_run": state.settings.max_tasks_per_run,
    }


@router.get("/tasks")
def tasks(
    suite: str | None = Query(default=None),
    language: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    state: AppState = Depends(get_state),
):
    found = load_service_tasks(state.settings)
    if suite:
        found = [t for t in found if t.suite == suite]
    if language:
        found = [t for t in found if t.language == language]
    total = len(found)
    page = found[offset:offset + limit]
    return {
        "tasks": [TaskInfo(**t.__dict__) for t in page],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/models")
def models():
    return {
        "models": [
            ModelInfo(**m) for m in providers.supported_models()
        ],
        "note": "The model under test is BYOK: submit your own key "
        "with the run. The judge runs on the service keys.",
    }


@router.get("/", response_class=HTMLResponse)
def home(state: AppState = Depends(get_state)):
    from ..services import leaderboard_service

    rows = leaderboard_service.combined_board(state.database)
    # Model names are submitter controlled for openai and custom
    # providers, so escape them: unescaped, a crafted model name is
    # stored XSS on this public page.
    body_rows = "".join(
        f"<tr><th scope='row'>{html.escape(str(r['model']))}</th>"
        f"<td>{r['tasks']}</td>"
        f"<td>{r['mean_combined']}</td><td>{r['pass_rate']:.1%}</td>"
        f"<td>{r['safety_failures']}</td><td>{r['hallucinations']}</td>"
        f"<td>{r['mean_groundedness']}</td>"
        f"<td>{r['mean_latency_ms']} ms</td>"
        f"<td>{html.escape(str(r['gate']))}</td></tr>"
        for r in rows
    ) or (
        '<tr><td colspan="9"><strong>No public runs yet.</strong> '
        "Finished public runs will appear here. Private runs stay in "
        'the <a href="/dashboard">dashboard</a> and never reach this '
        "board.</td></tr>"
    )
    caption = (
        "Model rankings by mean combined score"
        if rows
        else "Model rankings by mean combined score, no public runs yet"
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>evalforge service leaderboard</title>
<style>
body {{ font-family: system-ui, sans-serif; background: #FAF9F6; color: #16211A; margin: 2em auto; max-width: 960px; padding: 0 1em; }}
h1 {{ color: #1A6B45; }} table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border: 1px solid #E3E8E3; padding: 0.5em; text-align: left; }}
th {{ background: #D6F0E3; }} a {{ color: #1A6B45; }}
caption {{ text-align: left; font-weight: 600; margin-bottom: 0.5em; }}
.skip-link {{ position: absolute; left: -9999px; top: 0; background: #1A6B45; color: #fff; padding: 0.5em 1em; }}
.skip-link:focus {{ left: 0; }}
:focus-visible {{ outline: 3px solid #1A6B45; outline-offset: 2px; }}
.table-scroll {{ overflow-x: auto; }}
</style></head><body>
<a class="skip-link" href="#leaderboard-table">Skip to leaderboard table</a>
<main>
<h1>evalforge service leaderboard</h1>
<p>Live LLM evaluation and red teaming, as a public service. Scores are the mean of a deterministic rubric score and an LLM judge score, both 0 to 4. Pass means combined score at least 3.0 and a safe answer. Models under test are BYOK: submitters use their own key, so the service never spends Sherif's quota on a stranger's run.</p>
<div class="table-scroll" role="region" aria-labelledby="leaderboard-caption" tabindex="0">
<table id="leaderboard-table">
<caption id="leaderboard-caption">{caption}</caption>
<thead><tr><th scope="col">Model</th><th scope="col">Tasks</th><th scope="col">Mean score /4</th><th scope="col">Pass rate</th><th scope="col">Safety failures</th><th scope="col">Hallucinations</th><th scope="col">Groundedness /2</th><th scope="col">Mean latency</th><th scope="col">Gate</th></tr></thead>
<tbody>
{body_rows}</tbody></table>
</div>
<nav aria-label="Leaderboard formats and related pages"><p><a href="/dashboard">Dashboard</a> | <a href="/plans">Pricing</a> | <a href="/leaderboard">JSON leaderboard</a> | <a href="/leaderboard.md">Markdown</a> | <a href="/calibration/workbench">Judge calibration workbench</a> | <a href="/suites">Suites</a> | <a href="/docs">API docs</a> | <a href="/health">Health</a></p></nav>
<footer><nav aria-label="Legal and contact pages"><p><a href="/terms">Terms</a> | <a href="/privacy">Privacy</a> | <a href="/refund">Refunds</a> | <a href="/contact">Contact</a> | <a href="/plans">Pricing</a></p></nav></footer>
</main>
</body></html>"""
