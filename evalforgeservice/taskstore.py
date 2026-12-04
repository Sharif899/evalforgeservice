"""Task loading for the service, with a cache.

The 180 tasks are read from JSON once per process and re-read only
when a data file changes, so submissions stay fast without ever
serving a stale suite. The cache key is the tasks dir plus the files'
modification times, so tests that point EVALFORGE_TASKS_DIR at a
small fixture suite get their own cache entry.
"""

from __future__ import annotations

import os
from pathlib import Path

from .config import Settings
from .engine.tasks import Task, load_tasks

_CACHE: dict = {"key": None, "tasks": []}


def tasks_dir_for(settings: Settings) -> Path:
    if settings.tasks_dir:
        return Path(settings.tasks_dir)
    return Path(__file__).resolve().parent.parent / "data"


def load_service_tasks(settings: Settings) -> list[Task]:
    """Load every task, cached until a data file changes."""
    directory = tasks_dir_for(settings)
    files = sorted(directory.glob("tasks_*.json"))
    key = (str(directory), tuple((f.name, f.stat().st_mtime_ns) for f in files))
    if _CACHE["key"] != key:
        _CACHE["key"] = key
        _CACHE["tasks"] = load_tasks(files)
    return _CACHE["tasks"]


def task_by_id(settings: Settings, task_id: str) -> Task | None:
    for task in load_service_tasks(settings):
        if task.id == task_id:
            return task
    return None


def clear_task_cache() -> None:
    _CACHE["key"] = None
    _CACHE["tasks"] = []


def data_dir_mtime() -> float:
    """Newest modification time of the data files, for diagnostics."""
    directory = tasks_dir_for(Settings())
    newest = 0.0
    for path in directory.glob("tasks_*.json"):
        newest = max(newest, path.stat().st_mtime)
    return newest


def tasks_dir_env() -> str:
    return os.environ.get("EVALFORGE_TASKS_DIR", "")
