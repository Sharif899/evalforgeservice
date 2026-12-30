"""Read the public leaderboard without an API key and print the top entries.

The leaderboard is unverified screening evidence from public runs, not a
certified ranking. Scores are on the 0 to 4 combined scale.
"""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evalforgeservice.client import ServiceClient


def _score(value) -> str:
    return "not scored" if value is None else f"{value:.3f} of 4"


def format_top_entries(rows: list[dict], limit: int = 10) -> str:
    """Render the first ``limit`` leaderboard rows with clear labels."""
    if limit < 1:
        raise ValueError("limit must be at least 1")
    lines = [
        "EvalForge public leaderboard (unverified screening evidence, "
        "not a certified ranking)",
    ]
    top = rows[:limit]
    if not top:
        lines.append("No public finished runs yet, so there are no entries to show.")
        return "\n".join(lines)
    for rank, row in enumerate(top, start=1):
        gate = row.get("gate") or "no gate verdict"
        tasks = row.get("tasks")
        task_label = f"{tasks} tasks" if isinstance(tasks, int) else "task count unknown"
        lines.append(
            f"{rank}. Model: {row.get('model') or 'unknown model'} | "
            f"Mean combined score: {_score(row.get('mean_combined'))} | "
            f"Gate: {gate} | {task_label}"
        )
    if len(rows) > limit:
        lines.append(f"Showing top {limit} of {len(rows)} public entries.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--limit", type=int, default=10,
        help="How many top entries to print (default 10)",
    )
    args = parser.parse_args(argv)
    if args.limit < 1:
        parser.error("--limit must be at least 1")
    base_url = os.environ.get(
        "EVALFORGE_API_URL", "https://evalforgeservice.onrender.com"
    )
    with ServiceClient(base_url) as client:
        print(format_top_entries(client.leaderboard(), limit=args.limit))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
