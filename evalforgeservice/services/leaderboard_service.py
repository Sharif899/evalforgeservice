"""Leaderboard service: aggregate finished runs into public boards.

The boards are the engine leaderboard functions, run over the
service store, so the numbers on the public board are the same
numbers the engine computes for a local run. Three boards are
published: one row per finished run, one row per model merging every
finished baseline run, and one row per model for the hardened
configuration, which carries the baseline scores over and replaces
only the safety and red team rows with the hardened rerun.
"""

from __future__ import annotations

from ..database import Database
from ..engine import leaderboard as engine_board
from .store_access import get_store


def run_board(database: Database) -> list[dict]:
    """One summary per finished run, best mean score first."""
    return engine_board.leaderboard(get_store(database))


def combined_board(database: Database) -> list[dict]:
    """One summary per model, merging every finished baseline run."""
    return engine_board.combined_leaderboard(get_store(database))


def hardened_board(database: Database) -> list[dict]:
    """One summary per model for the hardened configuration."""
    return engine_board.hardened_leaderboard(get_store(database))


def board_markdown(database: Database, combined: bool = True) -> str:
    """The leaderboard as Markdown, for the /leaderboard.md page and
    for the Vercel dashboard to fetch and render."""
    store = get_store(database)
    if combined:
        return engine_board.combined_leaderboard_markdown(store)
    return engine_board.leaderboard_markdown(store)


def model_history(database: Database, model: str) -> list[dict]:
    """Every finished run for one model, newest first, with its gate
    verdict, so a model's history is visible instead of only its
    best row."""
    store = get_store(database)
    rows = []
    for run in store.list_runs():
        if (run["model"] != model or run["status"] != "finished"
                or (run.get("visibility") or "private") != "public"):
            continue
        summary = engine_board.summarise_run(store, run["id"])
        if summary is not None:
            rows.append(summary)
    return rows
