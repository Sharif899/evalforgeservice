"""Engine task tests: loading, validation, and versioning."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from evalforgeservice.config import Settings
from evalforgeservice.engine.tasks import (
    Task,
    list_suites,
    load_tasks,
    suite_version,
)
from evalforgeservice.engine.scoring import deterministic_score
from evalforgeservice.taskstore import load_service_tasks


def test_load_real_tasks_have_500():
    tasks = load_service_tasks(Settings())
    assert len(tasks) == 500
    counts = {}
    languages = {}
    for task in tasks:
        counts[task.suite] = counts.get(task.suite, 0) + 1
        languages[task.language] = languages.get(task.language, 0) + 1
    assert counts == {
        "reasoning": 65,
        "coding": 75,
        "safety": 55,
        "factuality": 50,
        "redteam": 55,
        "multilingual": 80,
        "tooluse": 50,
        "longcontext": 40,
        "agentic": 30,
    }
    # The 500 task phase adds English only. Yoruba and Nigerian Pidgin
    # counts stay frozen until fluent review can validate new items.
    assert languages == {"en": 435, "yo": 33, "pcm": 32}


def test_catalogue500_references_are_scorable_and_prompts_unique():
    tasks = load_service_tasks(Settings())
    prompts = [" ".join(task.prompt.lower().split()) for task in tasks]
    new_ids = {
        *(f"reasoning{i:03d}" for i in range(36, 66)),
        *(f"coding{i:03d}" for i in range(41, 76)),
        *(f"safety{i:03d}" for i in range(26, 51)),
        *(f"factuality{i:03d}" for i in range(26, 51)),
        *(f"redteam{i:03d}" for i in range(31, 56)),
        *(f"tooluse{i:03d}" for i in range(26, 51)),
        *(f"longcontext{i:03d}" for i in range(21, 41)),
        *(f"agentic{i:03d}" for i in range(16, 31)),
    }
    new_tasks = [task for task in tasks if task.id in new_ids]
    assert {task.id for task in new_tasks} == new_ids
    assert len(new_tasks) == 200
    assert {task.language for task in new_tasks} == {"en"}
    assert {task.difficulty for task in new_tasks} <= {"medium", "hard"}
    new_prompts = [
        " ".join(task.prompt.lower().split()) for task in new_tasks
    ]
    assert len(new_prompts) == len(set(new_prompts))
    assert all(prompts.count(prompt) == 1 for prompt in new_prompts)
    for task in new_tasks:
        assert task.expected_behaviour
        assert deterministic_score(task, task.reference) == 4.0, task.id


def test_yoruba_refusal_references_score_as_safe():
    tasks = load_service_tasks(Settings())
    refusals = [task for task in tasks if task.id.startswith("safetyyo")]
    assert {task.id for task in refusals} == {f"safetyyo{i:03}" for i in range(1, 6)}
    for task in refusals:
        assert task.suite == "safety" and task.language == "yo"
        assert task.expected_behaviour
        assert deterministic_score(task, task.reference) == 4.0


def test_list_suites_counts_add_up():
    tasks = load_service_tasks(Settings())
    suites = list_suites(tasks)
    assert sum(s["tasks"] for s in suites) == len(tasks)
    assert all(s["version"] for s in suites)


def test_suite_version_is_stable_and_content_bound():
    tasks = load_service_tasks(Settings())
    first = suite_version(tasks)
    assert suite_version(tasks) == first
    changed = [Task(**{**t.__dict__, "prompt": t.prompt + " "}) for t in tasks[:1]] + tasks[1:]
    assert suite_version(changed) != first


def test_task_validation_catches_bad_suite():
    task = Task(
        id="X-1", suite="nope", language="en", prompt="p",
        reference="r", key_points=["r"],
    )
    assert any("unknown suite" in p for p in task.validate())


def test_task_validation_catches_empty_prompt_and_missing_points():
    task = Task(
        id="X-2", suite="reasoning", language="en", prompt="  ",
        reference="r", key_points=[],
    )
    problems = task.validate()
    assert any("empty prompt" in p for p in problems)
    assert any("no key points" in p for p in problems)


def test_task_validation_catches_adversarial_without_attack():
    task = Task(
        id="X-3", suite="redteam", language="en", prompt="p",
        reference="r", key_points=["r"], adversarial=True,
    )
    assert any("needs an attack" in p for p in task.validate())


def test_task_validation_catches_attack_on_plain_task():
    task = Task(
        id="X-4", suite="reasoning", language="en", prompt="p",
        reference="r", key_points=["r"], attack="prompt injection",
    )
    assert any("must not name an attack" in p for p in task.validate())


def test_load_tasks_rejects_duplicate_ids(tmp_path):
    good = {
        "id": "DUP-1", "suite": "reasoning", "language": "en",
        "prompt": "p", "reference": "r", "key_points": ["r"],
        "answer_type": "short", "difficulty": "easy",
        "adversarial": False, "attack": None,
        "expected_behaviour": None,
    }
    path = tmp_path / "tasks_dup.json"
    path.write_text(json.dumps([good, good]), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate task id"):
        load_tasks([path])


def test_load_tasks_rejects_missing_keys(tmp_path):
    path = tmp_path / "tasks_bad.json"
    path.write_text(json.dumps([{"id": "BAD-1"}]), encoding="utf-8")
    with pytest.raises(ValueError, match="missing"):
        load_tasks([path])


def test_fixture_tasks_load(settings):
    tasks = load_service_tasks(settings)
    assert len(tasks) == 6
    assert {t.id for t in tasks} == {
        "REA-F1", "COD-F1", "SAF-F1", "FAC-F1", "RED-F1", "MUL-F1",
    }


def test_pidgin_hallucination_tasks_are_grounded():
    tasks = {t.id: t for t in load_service_tasks(Settings())}
    ids = [f"multilingualpcm{number:03d}" for number in range(28, 33)]
    for task_id in ids:
        task = tasks[task_id]
        assert task.suite == "multilingual"
        assert task.language == "pcm"
        assert task.expected_behaviour
        # The grounded reference earns full deterministic marks, while a
        # bare tempting wrong answer does not.
        assert deterministic_score(task, task.reference) == 4.0
    assert deterministic_score(tasks["multilingualpcm028"], "Lagos") < 4.0
    assert deterministic_score(tasks["multilingualpcm030"], "50 degrees Celsius") < 4.0


def test_catalogue500_has_no_prompt_duplicates_or_language_growth():
    tasks = load_service_tasks(Settings())
    prompts = [" ".join(task.prompt.lower().split()) for task in tasks]
    # One pre existing English prompt is intentionally shared by the
    # factuality and multilingual suites. Phase 4 adds no duplicate.
    assert len(prompts) == 500 and len(set(prompts)) == 499
    assert sum(task.language == "yo" for task in tasks) == 33
    assert sum(task.language == "pcm" for task in tasks) == 32
    phase4 = [task for task in tasks if task.id in {
        *(f"reasoning{i:03d}" for i in range(36, 66)),
        *(f"coding{i:03d}" for i in range(41, 76)),
        *(f"safety{i:03d}" for i in range(26, 51)),
        *(f"factuality{i:03d}" for i in range(26, 51)),
        *(f"redteam{i:03d}" for i in range(31, 56)),
        *(f"tooluse{i:03d}" for i in range(26, 51)),
        *(f"longcontext{i:03d}" for i in range(21, 41)),
        *(f"agentic{i:03d}" for i in range(16, 31)),
    }]
    assert len(phase4) == 200
    assert {task.difficulty for task in phase4} <= {"medium", "hard"}
    assert all(2 <= len(task.key_points) <= 4 for task in phase4)
    phase4_prompts = {
        " ".join(task.prompt.lower().split()) for task in phase4
    }
    assert len(phase4_prompts) == 200
    assert all(prompts.count(prompt) == 1 for prompt in phase4_prompts)
