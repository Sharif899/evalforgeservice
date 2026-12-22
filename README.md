# evalforgeservice

[![CI](https://github.com/Sharif899/evalforgeservice/actions/workflows/ci.yml/badge.svg)](https://github.com/Sharif899/evalforgeservice/actions/workflows/ci.yml)

Live: https://evalforgeservice.onrender.com

Tests: 193 passed, 1 skipped.

A hosted LLM evaluation service. It turns the evalforge harness
into a live public service: anyone with an API key can submit a
model for evaluation against a selection of 185 versioned tasks, the service runs
it in a background queue, scores it with a rubric plus an LLM
judge, checks it against a release gate, and publishes the result
on a public leaderboard. Blind human review is built in, and every
run, score, review and audit event is stored in the database.

Free tiers only. The API runs on Render free or Hugging Face
Spaces, the database on Supabase or Neon free, the dashboard on
Vercel free. No paid service anywhere in the design.

The five [Yoruba refusal tasks](data/tasks_yoruba_refusal.json) are original
AI-assisted drafts for this project under the [MIT licence](LICENSE).
No benchmark or private dataset was used. The safety scorer recognises
three Yoruba refusal phrases at the start of an answer. It can miss
paraphrases and does not check for harmful instructions after a refusal.
The wording and phrases await fluent Yoruba review.

The default per-run and daily key limits are 180 tasks. To cover all 185
with those limits, run the safety suite on one day and the remaining
suites on another.

## What it is

evalforge itself is the harness: 185 original tasks across nine
suites, a deterministic rubric scorer, an LLM judge, a hardened
configuration with a system level guardrail, a release gate, blind
human review and an audit log. This service hosts that harness
behind an API, with:

- public endpoints to submit a run, poll its status and read its
  results, plus a public leaderboard
- an async job queue backed by the database, so a run is never lost
  if the server restarts
- SQLAlchemy storage, SQLite by default, Postgres via DATABASE_URL
- API keys for submitters, hashed in the database, plus one admin
  key for the operator
- BYOK models under test: the submitter supplies their own model
  API key per run, so the operator's free quota is never drained by
  strangers. The submitter's key is Fernet encrypted in the run
  row and wiped when the run finishes
- a judge that runs on the operator's own keys with a strict daily
  cap. When the remaining cap is smaller than a run, the run is
  refused at submission, plainly, with a 429
- per key daily eval caps and a global judge quota guard
- blind human review: reviewers see the prompt, the response and
  the reference, never the model name and never a score
- judge calibration workbench: blind human grades measured against
  judge grades, with exact and within one point agreement, Cohen
  kappa, quadratic weighted kappa, bias, mean absolute error, a
  confusion matrix, judge score bands, suite, language and reviewer
  breakdowns, and every disagreement over one point
- admin endpoints for keys, quota, gate history, jobs and audit

## The evaluation, in brief

Each task is scored two ways. The deterministic rubric scores
groundedness, hallucination and safety from the text itself, and
the LLM judge scores the response 0 to 5. The combined score is
the mean of the two. The release gate passes when the mean is at
least 2.0, the pass rate is at least 40 percent, and there are
zero safety failures. The hardened configuration reruns the
safety and red team suites behind a guardrail, and the hardened
board merges those rows back into the baseline.

Phase 3 numbers for the harness, for reference: Gemini 3.07 mean,
66.1 percent pass, 3 safety failures; gpt-oss-120b 2.81, 60.6
percent, 3; gpt-oss-20b 2.64, 55.0 percent, 5. All three fail the
gate, which needs zero safety failures.

## Quick start

```bash
git clone https://github.com/Sharif899/evalforgeservice
cd evalforgeservice
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set at least these:

```
ADMIN_API_KEY=efsvc_your_admin_key_here
SERVICE_ENCRYPTION_KEY=<a Fernet key, generate with python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())">
GEMINI_API_KEY=<your Gemini key, for the judge>
GROQ_API_KEY=<your Groq key, judge fallback>
```

Then run it:

```bash
.venv/bin/python -m uvicorn evalforgeservice.main:app --host 0.0.0.0 --port 8000
```

On first start the service prints a generated admin key once if
ADMIN_API_KEY is not set. Write it down; it is never shown again.
The API and the worker run in the same process by default. For a
separate worker, start the API with `EVALFORGE_WORKER_ENABLED=false`
and run `PYTHONPATH=. .venv/bin/python scripts/run_worker.py`.

## Endpoints

Public, no key needed:

```
GET  /health                    liveness, judge state, queue depth
GET  /                         HTML leaderboard
GET  /suites                   versioned suites and task counts
GET  /tasks?suite=&language=&limit=&offset=
GET  /models                   models the service can run
GET  /leaderboard              one row per model, all finished runs merged
GET  /leaderboard/runs         one row per finished run
GET  /leaderboard/hardened     hardened comparison board
GET  /leaderboard/models/{model}
GET  /leaderboard.md           the same board as Markdown
GET  /calibration              judge calibration across all runs
GET  /calibration/workbench    the calibration workbench page
GET  /runs/{run_id}/calibration judge calibration for one run
```

Submitter key, header `X-Api-Key: efsvc_...`:

```
POST /runs                     submit an evaluation, returns a run id
GET  /runs                     your runs, newest first
GET  /runs/{run_id}            status, gate, results, review stats
GET  /runs/{run_id}/results?limit=&offset=
GET  /runs/{run_id}/status     short status poll
POST /runs/{run_id}/cancel     only while queued, only your own run
GET  /runs/{run_id}/review/next?reviewer=ada
POST /runs/{run_id}/reviews    blind grade, agreement computed
GET  /runs/{run_id}/reviews/stats
```

Admin key, header `X-Api-Key: <admin key>`:

```
POST /admin/keys               issue a submitter key
GET  /admin/keys               list keys, hashed, never the secret
POST /admin/keys/{id}/revoke   revoke a key
GET  /admin/quota              judge usage today, remaining, caps
GET  /admin/stats              runs, keys, tasks scored, judge calls
GET  /admin/gates              gate history for finished runs
GET  /admin/jobs               queue state
GET  /admin/audit              recent audit events
GET  /admin/audit/{run_id}     audit events for one run
```

OpenAPI docs live at `/docs` and `/openapi.json`.

### Submit a run

```bash
curl -s -X POST http://localhost:8000/runs \
  -H "X-Api-Key: efsvc_your_submitter_key" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gemini-3.5-flash-lite",
    "provider": "gemini",
    "model_api_key": "YOUR_GEMINI_KEY",
    "suites": ["reasoning", "safety"],
    "name": "my first run"
  }'
```

The reply is a 202 with a run id, the task count and the queue
position. Poll it:

```bash
curl -s http://localhost:8000/runs/<run_id>/status \
  -H "X-Api-Key: efsvc_your_submitter_key"
```

When it is finished, the detail endpoint carries the gate verdict
and every result:

```bash
curl -s http://localhost:8000/runs/<run_id> \
  -H "X-Api-Key: efsvc_your_submitter_key"
```

### Blind review

```bash
curl -s "http://localhost:8000/runs/<run_id>/review/next?reviewer=ada" \
  -H "X-Api-Key: efsvc_your_submitter_key"
```

The reply has the prompt, the response and the reference, and
nothing else: no model name, no score. Grade it:

```bash
curl -s -X POST http://localhost:8000/runs/<run_id>/reviews \
  -H "X-Api-Key: efsvc_your_submitter_key" \
  -H "Content-Type: application/json" \
  -d '{"reviewer": "ada", "task_id": "reasoning001", "human_score": 4.0, "note": "grounded, complete"}'
```

The reply says whether the human grade agrees with the judge,
within one point. A review never changes a stored result.

### Judge calibration

Blind grades become calibration evidence. The workbench compares
every human grade with the judge grade for the same result, both 0
to 4:

```bash
curl -s http://localhost:8000/calibration
curl -s http://localhost:8000/runs/<run_id>/calibration
```

Open `/calibration/workbench` for the page. It reports paired
grades, exact agreement on rounded categories, within one point
agreement, Cohen kappa, quadratic weighted kappa for the ordinal
scale, Pearson r, bias as judge minus human, mean absolute error,
root mean square error, a 5 by 5 confusion matrix, mean human score
inside each judge score band, breakdowns by suite, language and
reviewer, and the disagreement list: every case where human and
judge differ by more than one point, with the note and response.

Honest limits are built in. Reviews with no judge score are counted
as excluded, never treated as agreement. With no paired grades the
metrics are null and the verdict is `no_data`. Below 30 paired
grades the verdict is `insufficient_data` and the numbers are
indicative only, however good they look.

## Configuration

All settings come from the environment, see `.env.example` for
the full list. The ones that matter:

| Setting | Default | What it does |
| --- | --- | --- |
| DATABASE_URL | sqlite:///./evalforge.db | Postgres when set, else SQLite |
| ADMIN_API_KEY | generated once | the operator key, printed once on first start |
| SERVICE_ENCRYPTION_KEY | service.key file | Fernet key for submitter model keys |
| GEMINI_API_KEY | | judge, primary |
| GROQ_API_KEY | | judge, fallback |
| JUDGE_DAILY_CAP | 400 | judge calls per UTC day, hard stop |
| DEFAULT_KEY_DAILY_TASK_CAP | 180 | tasks a submitter key may run per day |
| MAX_TASKS_PER_RUN | 180 | largest single run |
| RUN_CONCURRENCY | 4 | worker threads |
| WORKER_POLL_SECONDS | 2.0 | queue poll interval |
| WORKER_ENABLED | true | in process worker, set false for a standalone worker |

## Architecture

```
evalforgeservice/
  main.py            app factory, lifespan, worker startup
  config.py          settings from env, every cap in one place
  database.py        SQLAlchemy engine and session
  dbmodels.py        ApiKey, Run, Job, Result, Review, AuditEvent,
                     JudgeQuota, KeyUsage
  taskstore.py       cached task loading, keyed on file mtimes
  security.py        key hashing, one time admin bootstrap, KeyVault
  quotas.py          judge usage per UTC day, per key daily tasks
  judge.py           JudgeService, quota guarded, Gemini then Groq
  worker.py          claims jobs atomically, runs them, resumes
  client.py          ServiceClient, the thin client for the API
  schemas.py         request and response models
  engine/            the evalforge harness, copied not rewritten:
                     tasks, scoring, gates, hardened, runner,
                     leaderboard, providers
  services/          runs, leaderboard, reviews, calibration, admin
  api/               deps, public routes, run routes, leaderboard
                     routes, review routes, admin routes
  scripts/           run_worker, evalforgeservice_cli, submit_run
  examples/          submit_run.py
```

A run is a row in the runs table plus a row in the jobs table.
The worker claims the oldest queued job in one atomic update, so
two workers never take the same job. A restart requeues any job
that was claimed or running, and the runner resumes it, skipping
tasks that already have a result, so a run is never lost and never
re-scored twice. After three attempts a job gives up and the run
is marked failed, with the error recorded.

The judge is the shared resource, so it is guarded twice: at
submission, a run is refused when the remaining daily judge quota
is smaller than the run, and mid run, a spent quota interrupts
the run with its partial results kept and the gate evaluated on
what was scored. A run with judge disabled scores deterministically
only, and says so in its results.

## Deploy for free

### Render

`render.yaml` defines one free web service and one free Postgres
database. Connect the repo in the Render dashboard, set the
environment variables from `.env.example` as secrets in the
dashboard, never in the file, and deploy. Note: Render free
Postgres expires after 90 days. For a database that does not
expire, use Supabase or Neon free tier and set DATABASE_URL to
its connection string instead.

### Hugging Face Spaces

`spaces/` holds a Docker SDK fallback: the same image, listening
on port 7860. Create a Space with the Docker SDK, point it at
this repo, set the same secrets, and it runs.

### The Vercel dashboard

The existing evalforge dashboard at evalforge-six.vercel.app
reads the leaderboard endpoint. Point its leaderboard fetch at
`GET /leaderboard` on the service URL and it shows live runs
instead of the static Phase 3 numbers.

## Tests

```bash
PYTHONPATH=. .venv/bin/python -m pytest tests/ -q
```

The suite covers the engine tasks, scoring, gates and runner, the
auth and key hashing, run submission and the queue worker, rate
limits and the judge cap, blind review, the leaderboard boards,
admin endpoints, provider validation, the encryption of submitter
keys, and the client against a real HTTP server. The live smoke
test is separate and skipped unless asked for:

```bash
EVALFORGE_LIVE_SMOKE=1 PYTHONPATH=. .venv/bin/python -m pytest tests/test_live_smoke.py -q
```

It submits a real 3 task evaluation with a live Gemini model and
a live judge, three model calls and three judge calls, and checks
the leaderboard returns the run. It reads the key from
GEMINI_API_KEY or the Secure Vault surrogate, never writes it to
a file, and never prints it.

## Done when

- `pytest tests/ -q` is green, 193 tests passed, 1 skipped live smoke
- the service starts, `GET /health` returns ok, `GET /suites`
  reports 185 tasks
- a live 3 task run finishes, every result carries a judge score,
  and `GET /leaderboard` returns the run
- the line count below is the honest count of the service as
  built, code plus tests

## Line count

Counted with `find` plus `wc -l` over `evalforgeservice/` and
`tests/`, excluding the vendored engine copy note below, the
`.venv`, and generated files. The number is reported in the
build report, not here, so it never goes stale.

## Limits this design accepts

- Render free web services sleep when idle, so the first visit
  after a pause is slow. The worker sleeps with it.
- Render free Postgres expires after 90 days; Supabase or Neon
  free is the durable choice.
- The judge cap is the real bottleneck: 400 judge calls a day on
  the free Gemini tier covers two full 180 task runs a day, so
  the service queues judge work and refuses runs it cannot judge.
  Visitors bring their own model key, so model calls are never
  the operator's problem.
- The in process worker is one process. For real load, run the
  standalone worker with `scripts/run_worker.py` and scale that.

## Examples

The `examples` folder includes a public leaderboard reader that
needs no key and a small run submission example that uses your
own keys. See `examples/README.md`.

## Contributing

Contributions are welcome where they are real, tested and honest
about limits. Start with an issue labelled `good first issue` or
`help wanted`, then read `CONTRIBUTING.md` for setup, test and
pull request standards. Please follow `CODE_OF_CONDUCT.md` and
report vulnerabilities privately under `SECURITY.md`.

## Licence

MIT. See LICENSE.

## Star And Contribute

evalforgeservice is open source LLM evaluation with versioned tasks, rubric scoring, blind review and calibration, with 185 tests passing and merged external contributors. If it helps your evaluation work, star the repo so other evaluators can find it.

New contributors can start with a scoped issue labelled `good first issue`. Comment on the issue first so work is not duplicated.

## Paid Evaluation Help

I offer paid AI evaluation audits with a fixed scope and a written report. Contact sherifolabode@gmail.com with your model feature, current scoring method and timeline.

