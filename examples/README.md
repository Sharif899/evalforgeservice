# Examples

These examples use the public client in `evalforgeservice.client`.

## Read the public leaderboard

No key is needed:

```bash
python examples/read_leaderboard.py --limit 10
```

It prints ranked, labelled top entries and states plainly that the board is
unverified screening evidence, not a certified ranking. An empty board is
reported as no public finished runs yet.

Set `EVALFORGE_API_URL` to use a local service instead of the live service.

## Submit a small run

Submitting costs model calls and judge calls. Use your own keys and start with a small task set:

```bash
EVALFORGE_API_URL=http://127.0.0.1:8000 \
EVALFORGE_API_KEY=your_submitter_key \
MODEL_API_KEY=your_model_key \
python examples/submit_run.py
```

Never commit a real key or paste one into an issue or pull request.

## Blind human review

[Grade one answer](blind_review.md) with a keyless local fixture or an existing service run.

## Calibration worked example (synthetic data)

Compare judge scores against blind human scores using synthetic sample data
(clearly labelled as example data, never real evaluation results):

```bash
PYTHONPATH=. python examples/calibration_worked_example.py
```

Expected output on the 10 synthetic example pairs:

- Exact agreement rate: `0.500` (5/10)
- Within 1 point agreement: `0.900` (9/10)
- Bias (judge minus human): `+0.400` (mean human `2.20`, mean judge `2.60`)
- Mean absolute error (MAE): `0.600`, RMSE: `0.894`
- Cohen kappa: `0.367`, quadratic weighted kappa: `0.762`

**Limits:** This worked example uses synthetic data and has `n = 10` pairs,
which is below `MIN_RELIABLE_SAMPLE = 30`. Use it only to understand how the
calibration metrics behave, never as evidence of real judge accuracy.
