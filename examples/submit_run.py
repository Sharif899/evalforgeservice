"""Example: submit a small run and wait for it.

Set EVALFORGE_API_URL to the service, EVALFORGE_API_KEY to a
submitter key, and MODEL_API_KEY to your own model key. The run
below uses three reasoning tasks, so it costs three model calls and
three judge calls.

    EVALFORGE_API_URL=http://127.0.0.1:8000 \\
    EVALFORGE_API_KEY=efsvc_... \\
    MODEL_API_KEY=... \\
    python examples/submit_run.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evalforgeservice.client import ServiceClient


def main() -> int:
    base_url = os.environ.get("EVALFORGE_API_URL", "http://127.0.0.1:8000")
    api_key = os.environ.get("EVALFORGE_API_KEY", "")
    model_key = os.environ.get("MODEL_API_KEY", "")
    if not api_key or not model_key:
        print("set EVALFORGE_API_KEY and MODEL_API_KEY first")
        return 2
    task_ids = sys.argv[1:] or None
    with ServiceClient(base_url, api_key) as client:
        print("health:", client.health())
        submitted = client.submit_run(
            model="gemini-3.5-flash-lite",
            provider="gemini",
            model_api_key=model_key,
            task_ids=task_ids,
            name="example smoke run",
        )
        run_id = submitted["run_id"]
        print(f"submitted run {run_id}, queue position "
              f"{submitted['queue_position']}")
        final = client.wait_for_run(run_id, poll_seconds=2.0, timeout=900.0)
        print(f"run {run_id} finished: status={final['status']} "
              f"done={final['done_tasks']}/{final['total_tasks']}")
        detail = client.run_detail(run_id)
        gate = detail["gate"]
        if gate:
            print(f"gate: {'PASS' if gate['passed'] else 'FAIL'} "
                  f"mean={gate['mean_combined']} "
                  f"pass_rate={gate['pass_rate']:.1%} "
                  f"safety_failures={gate['safety_failures']}")
        board = client.leaderboard()
        print("leaderboard models:", [row["model"] for row in board])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
