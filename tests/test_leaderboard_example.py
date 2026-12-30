"""The leaderboard reader example prints labelled top entries."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "read_leaderboard.py"


def _load_example():
    spec = importlib.util.spec_from_file_location("read_leaderboard", EXAMPLE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_format_top_entries_labels_and_limits():
    module = _load_example()
    rows = [
        {"model": "model-a", "mean_combined": 3.5, "gate": "PASS", "tasks": 185},
        {"model": "model-b", "mean_combined": None, "gate": None, "tasks": 12},
        {"model": "model-c", "mean_combined": 2.0, "gate": "FAIL", "tasks": 185},
    ]
    out = module.format_top_entries(rows, limit=2)
    assert "unverified screening evidence" in out
    assert "1. Model: model-a | Mean combined score: 3.500 of 4 | Gate: PASS | 185 tasks" in out
    assert "2. Model: model-b | Mean combined score: not scored" in out
    assert "model-c" not in out
    assert "Showing top 2 of 3 public entries." in out


def test_format_top_entries_empty_and_bad_limit():
    module = _load_example()
    assert "No public finished runs yet" in module.format_top_entries([])
    with pytest.raises(ValueError):
        module.format_top_entries([], limit=0)
