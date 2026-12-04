"""Standalone worker process.

Run it when the deploy has a second free service for the worker, or
locally to run evaluations without starting the API:

    python scripts/run_worker.py

It uses the same settings as the API, claims jobs from the same
queue, and stops cleanly on Ctrl-C. When the API runs its in-process
worker too, the two workers share the queue safely: a job is claimed
atomically, so only one of them ever runs it.
"""

from __future__ import annotations

import signal
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evalforgeservice.config import settings
from evalforgeservice.database import Database
from evalforgeservice.judge import JudgeService
from evalforgeservice.security import KeyVault
from evalforgeservice.worker import Worker


def main() -> int:
    database = Database(settings)
    database.create_tables()
    vault = KeyVault(settings)
    judge_service = JudgeService(settings, database)
    worker = Worker(
        settings, database, vault, judge_service,
        name=settings.worker_name,
    )
    stop = threading.Event()

    def _handle_signal(signum, frame):
        stop.set()
        worker.stop()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)
    print(f"evalforgeservice worker starting ({worker.name})")
    worker.start()
    try:
        while worker.thread is not None and worker.thread.is_alive():
            worker.thread.join(timeout=1.0)
    except KeyboardInterrupt:
        worker.stop()
    print("evalforgeservice worker stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
