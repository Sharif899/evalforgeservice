"""Verify the calibration worked example runs and matches documented values."""

from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_example():
    path = Path(__file__).resolve().parents[1] / "examples" / "calibration_worked_example.py"
    spec = importlib.util.spec_from_file_location("calibration_worked_example", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_calibration_worked_example_matches_documented_values(capsys) -> None:
    mod = _load_example()
    metrics = mod.run_example()
    assert metrics["n"] == 10
    assert metrics["mean_human_score"] == 2.2
    assert metrics["mean_judge_score"] == 2.6
    assert metrics["exact_agreement_rate"] == 0.5
    assert metrics["within_one_agreement_rate"] == 0.9
    assert metrics["bias"] == 0.4
    assert metrics["mean_absolute_error"] == 0.6
    assert metrics["root_mean_square_error"] == 0.894
    assert metrics["cohen_kappa"] == 0.367
    assert metrics["quadratic_weighted_kappa"] == 0.762

    mod.main()
    out = capsys.readouterr().out
    assert "EXAMPLE DATA ONLY" in out
    assert "Exact agreement rate:       0.500" in out
    assert "Within-1-point agreement:   0.900" in out
    assert "Bias (judge - human):       +0.400" in out
    assert "minimum reliable sample size (30)" in out
