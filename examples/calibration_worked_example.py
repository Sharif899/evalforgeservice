"""Worked example: comparing judge scores against blind human scores.

NOTE: All scores below are SYNTHETIC EXAMPLE DATA created solely to
illustrate how EvalForgeService computes calibration metrics. They are
not real evaluation results and must not be cited as real model or judge
performance.
"""

from __future__ import annotations

from evalforgeservice.services.calibration import (
    MIN_RELIABLE_SAMPLE,
    _metrics,
)

# Synthetic example pairs of (blind_human_score, judge_score) on the 0-4 scale.
SYNTHETIC_PAIRS: list[tuple[float, float]] = [
    (4.0, 4.0),
    (3.0, 4.0),
    (3.0, 3.0),
    (2.0, 3.0),
    (2.0, 2.0),
    (1.0, 2.0),
    (1.0, 1.0),
    (0.0, 0.0),
    (4.0, 3.0),
    (2.0, 4.0),
]


def interpret(metrics: dict) -> str:
    """Return a plain-language interpretation of calibration metrics."""
    parts: list[str] = []
    exact = metrics["exact_agreement_rate"]
    within_one = metrics["within_one_agreement_rate"]
    bias = metrics["bias"]
    n = metrics["n"]

    parts.append(
        f"On {n} synthetic example pairs, the judge matched the blind human "
        f"category exactly {exact:.1%} of the time and landed within 1 point "
        f"{within_one:.1%} of the time."
    )
    if bias > 0:
        parts.append(
            f"Mean bias is {bias:+.3f} (judge scores slightly higher than human)."
        )
    elif bias < 0:
        parts.append(
            f"Mean bias is {bias:+.3f} (judge scores slightly lower than human)."
        )
    else:
        parts.append("Mean bias is 0.000 (no net high/low shift).")

    if n < MIN_RELIABLE_SAMPLE:
        parts.append(
            f"Limits: n={n} is below the minimum reliable sample size "
            f"({MIN_RELIABLE_SAMPLE}), so these figures are illustrative only "
            f"and have wide uncertainty. Synthetic example data is not real "
            f"calibration evidence."
        )
    return " ".join(parts)


def run_example() -> dict:
    """Compute metrics on the synthetic example pairs and return them."""
    return _metrics(SYNTHETIC_PAIRS)


def main() -> None:
    metrics = run_example()
    print("=== Synthetic Calibration Worked Example (EXAMPLE DATA ONLY) ===")
    print(f"Pairs (n):                  {metrics['n']}")
    print(f"Mean human score:           {metrics['mean_human_score']:.2f}")
    print(f"Mean judge score:           {metrics['mean_judge_score']:.2f}")
    print(f"Exact agreement rate:       {metrics['exact_agreement_rate']:.3f}")
    print(f"Within-1-point agreement:   {metrics['within_one_agreement_rate']:.3f}")
    print(f"Bias (judge - human):       {metrics['bias']:+.3f}")
    print(f"Mean absolute error (MAE):  {metrics['mean_absolute_error']:.3f}")
    print(f"Root mean square error:     {metrics['root_mean_square_error']:.3f}")
    print(f"Cohen kappa:                {metrics['cohen_kappa']:.3f}")
    print(f"Quadratic weighted kappa:   {metrics['quadratic_weighted_kappa']:.3f}")
    print()
    print("Interpretation:")
    print(interpret(metrics))


if __name__ == "__main__":
    main()
