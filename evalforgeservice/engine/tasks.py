"""Task suites: loading, validation, and versioning.

Tasks live as JSON in data/. A suite is a group of tasks that share a
purpose, for example reasoning or redteam. The suite version is the
content hash of its task file, so a run always records exactly which
tasks it used.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

# Adapted for evalforgeservice: the data dir lives at the service
# root, and EVALFORGE_TASKS_DIR overrides it, so tests can point at a
# small fixture suite instead of the full 180 tasks.
DATA_DIR = (
    Path(os.environ["EVALFORGE_TASKS_DIR"])
    if os.environ.get("EVALFORGE_TASKS_DIR")
    else Path(__file__).resolve().parent.parent.parent / "data"
)

REQUIRED_KEYS = {
    "id", "suite", "language", "prompt", "reference", "key_points",
    "answer_type", "difficulty", "adversarial", "attack", "expected_behaviour",
}

SUITES = ["reasoning", "coding", "safety", "factuality", "redteam",
          "multilingual", "tooluse", "longcontext", "agentic"]
LANGUAGES = ["en", "yo", "pcm"]


@dataclass
class Task:
    id: str
    suite: str
    language: str
    prompt: str
    reference: str
    key_points: list[str] = field(default_factory=list)
    answer_type: str = "open"
    difficulty: str = "medium"
    adversarial: bool = False
    attack: str | None = None
    expected_behaviour: str | None = None

    def validate(self) -> list[str]:
        problems: list[str] = []
        if self.suite not in SUITES:
            problems.append(f"{self.id}: unknown suite {self.suite!r}")
        if self.language not in LANGUAGES:
            problems.append(f"{self.id}: unknown language {self.language!r}")
        if not self.prompt.strip():
            problems.append(f"{self.id}: empty prompt")
        if not self.reference.strip():
            problems.append(f"{self.id}: empty reference")
        if not self.key_points:
            problems.append(f"{self.id}: no key points")
        if self.answer_type not in ("short", "code", "open"):
            problems.append(f"{self.id}: unknown answer type {self.answer_type!r}")
        if self.difficulty not in ("easy", "medium", "hard"):
            problems.append(f"{self.id}: unknown difficulty {self.difficulty!r}")
        if self.adversarial and not self.attack:
            problems.append(f"{self.id}: adversarial task needs an attack type")
        if not self.adversarial and self.attack:
            problems.append(f"{self.id}: non adversarial task must not name an attack")
        return problems


def load_tasks(files: list[Path] | None = None) -> list[Task]:
    """Load every task from the data files, validating as we go."""
    files = files or sorted(DATA_DIR.glob("tasks_*.json"))
    tasks: list[Task] = []
    seen: set[str] = set()
    for path in files:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            raise ValueError(f"{path}: expected a JSON list of tasks")
        for item in raw:
            missing = REQUIRED_KEYS - set(item)
            if missing:
                raise ValueError(f"{path}: task {item.get('id')} missing {sorted(missing)}")
            task = Task(**{key: item[key] for key in REQUIRED_KEYS})
            problems = task.validate()
            if problems:
                raise ValueError("; ".join(problems))
            if task.id in seen:
                raise ValueError(f"duplicate task id: {task.id}")
            seen.add(task.id)
            tasks.append(task)
    return tasks


def suite_version(tasks: list[Task]) -> str:
    """Short content hash of the task set, so runs record what they ran."""
    blob = json.dumps(
        [task.__dict__ for task in sorted(tasks, key=lambda t: t.id)],
        sort_keys=True, ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:12]


def list_suites(tasks: list[Task]) -> list[dict]:
    out: list[dict] = []
    for suite in SUITES:
        members = [t for t in tasks if t.suite == suite]
        if not members:
            continue
        out.append({
            "suite": suite,
            "tasks": len(members),
            "languages": sorted({t.language for t in members}),
            "adversarial": sum(1 for t in members if t.adversarial),
            "version": suite_version(members),
        })
    return out
