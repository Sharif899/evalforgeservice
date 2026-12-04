"""Leaderboard routes: the public boards, in JSON and Markdown.

The combined board is the one the Vercel dashboard reads: one row
per model, merging every finished baseline run, so a model ends with
one 180 task row. The runs board shows one row per finished run, and
the hardened board shows the hardened comparison. All three are
public and need no key.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse

from ..schemas import HardenedLeaderboardRow, LeaderboardRow
from ..services import leaderboard_service
from .deps import AppState, get_state

router = APIRouter()


@router.get("/leaderboard")
def leaderboard(state: AppState = Depends(get_state)):
    rows = leaderboard_service.combined_board(state.database)
    return {"leaderboard": [LeaderboardRow(**r) for r in rows]}


@router.get("/leaderboard/runs")
def leaderboard_runs(state: AppState = Depends(get_state)):
    rows = leaderboard_service.run_board(state.database)
    return {"leaderboard": [LeaderboardRow(**r) for r in rows]}


@router.get("/leaderboard/hardened")
def leaderboard_hardened(state: AppState = Depends(get_state)):
    rows = leaderboard_service.hardened_board(state.database)
    return {"leaderboard": [HardenedLeaderboardRow(**r) for r in rows]}


@router.get("/leaderboard/models/{model}")
def leaderboard_model(model: str, state: AppState = Depends(get_state)):
    rows = leaderboard_service.model_history(state.database, model)
    if not rows:
        raise HTTPException(
            status_code=404, detail="no finished runs for this model"
        )
    return {"model": model, "runs": [LeaderboardRow(**r) for r in rows]}


@router.get("/leaderboard.md", response_class=HTMLResponse)
def leaderboard_markdown(state: AppState = Depends(get_state)):
    text = leaderboard_service.board_markdown(state.database, combined=True)
    return HTMLResponse(f"<pre>{text}</pre>")
