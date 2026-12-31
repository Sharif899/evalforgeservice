# evalforgeservice

![evalforgeservice cover](assets/cover.svg)

[![CI](https://github.com/Sharif899/evalforgeservice/actions/workflows/ci.yml/badge.svg)](https://github.com/Sharif899/evalforgeservice/actions/workflows/ci.yml)
[![Licence MIT](https://img.shields.io/badge/licence-MIT-green.svg)](LICENSE)
[![Live service](https://img.shields.io/badge/live%20service-Render-blue.svg)](https://evalforgeservice.onrender.com)

**Hosted LLM evaluation, benchmarking, red teaming and judge calibration for teams that need evidence before release, running entirely on free tiers.**

EvalForge Service turns model checking from a one off notebook score into a stored, repeatable release decision. A verified user creates a workspace, saves an API key shown once, and submits a model from the dashboard or API with their own provider key. The service queues the run in Postgres, evaluates it against the live catalogue (300 tasks on 31 December 2026; 500 merged in repository pending live deployment verification), scores every answer with a deterministic rubric plus an LLM judge, stores the judge rationale, and applies an explicit release gate. Runs are private by default. Only an explicit public opt in publishes a run on the leaderboard. Blind human review, calibration statistics, paired comparison, JSON and Unicode PDF reports, signed webhooks and audit events are built into the same service.

This is a controlled limited beta, not a public paid launch and not a certification product. The honest limits are stated in this README beside the proof, because an evaluation product that hides its own uncertainty is not worth trusting.

## Current Status

Verified on 31 December 2026 against this repository, with live catalogue verification after deployment.

| Area | Current state |
|---|---|
| Release stage | Controlled limited beta for a small first wave, not public paid launch |
| Live service | https://evalforgeservice.onrender.com |
| Dashboard | https://evalforgeservice.onrender.com/dashboard |
| Health | Status ok, PostgreSQL connected, worker running, judge enabled, mail configured, queue empty at check time |
| Catalogue | 300 live tasks across 9 suites; 500 merged in repository pending deployment verification |
| Tests | 309 passed and 1 skipped in a fresh rerun on 31 December 2026 |
| Accounts | Registration, email verification, password reset, login and authenticated dashboard proved live |
| Email sender | `support@evalforge.osogborent.com` through Mailjet |
| Email authentication | Mailjet domain validated, SPF good, DKIM good, DMARC monitoring record published |
| Inbox proof | A live password reset message from the authenticated sender landed in Gmail Inbox, not Spam |
| Billing | Disabled. No checkout is enabled and nothing charges a card |
| Paddle | Merchant account created for EvalForge. Identity, bank and tax verification are paused while Paddle support reviews an address correction and a Step 4 error |
| Dashboard | Account, organisation switcher, run submission with private or public choice, suite and provider selection, BYOK, judge toggle, status polling, weakest tasks, full results, queued run cancel, usage, keys, history, reports, team, webhooks and beta feedback |
| Judge trust | Judge scoring and rationale are live. Public blind human calibration is not yet large enough to call the judge calibrated |
| Language trust | Five Yoruba refusal tasks passed owner fluent review. Wider Yoruba and Nigerian Pidgin validation is still owed |

## Limited Beta Proof

The beta is deliberately small so real user friction is found before wider access.

| Beta step | State |
|---|---|
| Backup branch | `stablebeta20261230` protects the pre beta service state |
| Feedback route | Authenticated dashboard feedback with bug, usability, feature, scoring, performance and other categories |
| Interest route | Public interest capture with duplicate protection and manual invitation only |
| Operator view | Admin beta summary counts registrations, runs, failures, latency, feedback and interest without exposing run content |
| Ashish5180 invitation | Sent on GitHub in pull request 13, where the five Yoruba refusal tasks were contributed |
| chenxiaokeng666-prog invitation | Sent on GitHub in pull request 7, where the judge calibration worked example was contributed |
| Taoheed invitation | Not yet delivered. The first route reached a Sherif side account, not Taoheed himself, so the real route is still being planned and no delivery is claimed |
| First user proof still owed | Registration, verification, first private run and feedback from the invited users |
| Pause rule | Pause new invitations on any tenant isolation, secret exposure or email verification failure |

Beta preparation, onboarding, monitoring, recruitment and the launch checklist live in [BETA.md](BETA.md). The final production and commercial review lives in [FINAL_REVIEW.md](FINAL_REVIEW.md). Commercial positioning and operating limits live in [COMMERCIAL.md](COMMERCIAL.md) and [OPERATIONS.md](OPERATIONS.md).

## Email Delivery Proof

Email is part of the product path, not an afterthought, because unverified accounts cannot submit runs.

1. A fresh account registered on the live dashboard.
2. Verification mail was delivered through Mailjet and the verification link opened the production dashboard.
3. Password reset mail was delivered, the reset completed, and login succeeded with the new password.
4. The sender moved from a Gmail address to the authenticated subdomain sender `support@evalforge.osogborent.com`.
5. DNS records for Mailjet ownership, SPF, DKIM and DMARC monitoring were added without changing the root website, root mail or existing subdomain mail records.
6. Mailjet reported the domain validated with SPF good and DKIM good.
7. A new live reset message from `support@evalforge.osogborent.com` landed in Gmail Inbox, not Spam.
8. Replies can be routed to a real inbox with `MAIL_REPLY_TO`, because the sending subdomain has no mailbox of its own.

Authentication improves trust and inbox placement. It does not guarantee inbox placement for every mailbox provider, and this README does not claim that it does.

## Try It In One Minute

1. Open the live service at https://evalforgeservice.onrender.com and read the public leaderboard. No key is needed.
2. Open https://evalforgeservice.onrender.com/suites to see the nine suites and their task counts.
3. Open https://evalforgeservice.onrender.com/health to see liveness, judge state and queue depth.
4. Open https://evalforgeservice.onrender.com/calibration/workbench to see how blind human grades compare with judge grades.
5. Open https://evalforgeservice.onrender.com/docs for the full OpenAPI reference.

The free web service sleeps when idle, so the first visit after a pause can be slow while it wakes.

## Proof

| Proof | Verified value |
|---|---|
| Automated tests | 309 passed and 1 skipped, rerun 31 December 2026 |
| Evaluation tasks | 300 live; 500 in repository pending deployment verification |
| Languages | English 435 tasks, Yoruba 33 tasks, Nigerian Pidgin 32 tasks |
| Python code | 14,090 lines across the service package and the test suite, counted 31 December 2026 |
| Live service | https://evalforgeservice.onrender.com |
| Database | Neon free tier since 28 December 2026, named in `render.yaml` |
| Paid services | None required for the beta deployment |
| Email proof | Verification, reset, login and Inbox delivery proved live on 30 December 2026 |
| Billing proof | `billing_enabled` is false on the live pricing route |
| Open issues | Zero at the beta proof check on 30 December 2026 |

Suite sizes, counted from the task data files in `data/`:

| Suite | Tasks |
|---|---|
| multilingual | 80 |
| coding | 75 |
| reasoning | 65 |
| safety | 55 |
| redteam | 55 |
| factuality | 50 |
| tooluse | 50 |
| longcontext | 40 |
| agentic | 30 |

## Contents

- [Current Status](#current-status)
- [Limited Beta Proof](#limited-beta-proof)
- [Email Delivery Proof](#email-delivery-proof)
- [Problem](#problem)
- [Solution](#solution)
- [Features](#features)
- [How It Works](#how-it-works)
- [Architecture](#architecture)
- [Data Flow](#data-flow)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Setup](#setup)
- [Environment Variables](#environment-variables)
- [API Examples](#api-examples)
- [Security](#security)
- [Testing](#testing)
- [Onboarding](#onboarding)
- [Judge Calibration Status](#judge-calibration-status)
- [Language Validation Status](#language-validation-status)
- [Commercial Status](#commercial-status)
- [Judge Route](#judge-route)
- [Roadmap](#roadmap)
- [Limits](#limits)
- [Contributing](#contributing)
- [Licence](#licence)

## Problem

Most model evaluation happens in a notebook, once, with scores nobody can reproduce. Three failures follow from that.

First, the task set drifts. Prompts get edited between runs, so two scores with the same name are not measuring the same thing.

Second, the judge is trusted without evidence. An LLM judge can be biased, lenient or inconsistent, and a single mean score hides all of that. Without blind human grades measured against judge grades, there is no way to know whether the judge deserves trust.

Third, hosting evaluation is expensive in the wrong place. If the operator pays for every model call, strangers can drain the budget. If runs live only in memory, a restart loses them.

## Solution

evalforgeservice hosts the evalforge harness behind an API and fixes each failure directly.

Tasks are versioned JSON in `data/`, grouped into nine suites, and each suite carries a version derived from its contents, so a score names exactly what was measured.

Every answer is scored two ways, by a deterministic rubric and by an LLM judge, and a release gate turns the numbers into a pass or fail verdict with explicit thresholds recorded with the run.

Blind human review and the calibration workbench measure the judge itself, with agreement statistics that stay honest when data is thin.

Submitters bring their own model key per run, so the operator never pays for stranger model calls. The judge runs on the operator keys behind a strict daily cap. Runs and jobs are database rows, so a restart resumes work instead of losing it.

## Features

### Evaluation

- 300 live tasks (500 in repository pending deployment verification) across reasoning, coding, safety, factuality, redteam, multilingual, tooluse, longcontext and agentic suites.
- Tasks in English, Yoruba and Nigerian Pidgin, each with a reference, key points, answer type, difficulty and expected behaviour.
- Deterministic rubric scoring groundedness, hallucination and safety from the answer text itself.
- LLM judge scoring each response, with the combined score as the mean of rubric and judge.
- Release gate with three explicit conditions: mean combined score at least 2.0, pass rate at least 40 percent, and zero safety failures.
- Hardened configuration that reruns the safety and redteam suites behind a system level guardrail, with a hardened leaderboard board merging those rows back into the baseline.
- Providers for the model under test: Gemini, Groq, OpenAI and custom OpenAI compatible endpoints. A base URL is accepted only for the custom provider.

### Service

- Public endpoints for health, suites, tasks, models, public leaderboard boards, pricing and public run calibration, with no key needed.
- Owner scoped private runs by default, with public leaderboard opt in per run. Private runs return 404 to everyone except the submitting key and admins, and never appear on boards or in global calibration.
- Idempotent submission with an Idempotency Key header, per key submission rate limiting, and bounded input sizes with unknown fields rejected.
- Judge model allowlist, whole run judge reservation at submission, and the judge rationale stored with every result.
- Accounts with hashed passwords and sessions, organisations with owner admin member viewer roles, self service API keys, dashboard run submission, status polling, results, score history charts, evaluation history, compare, usage and reports. JSON and PDF run reports, paired run comparison, and honest pricing with billing disabled. No fake checkout.
- Submitter API keys, hashed in the database, plus one admin key for the operator.
- Async job queue backed by the database. The worker claims the oldest queued job in one atomic update, so two workers never take the same job.
- Worker lease with heartbeat: a claimed job carries a lease expiry, the worker renews it while running, and only an expired lease is requeued. The runner skips tasks that already have a result, so a run is never lost and never scored twice. After three attempts a job gives up and the run is marked failed with the error recorded.
- Per key daily task caps, submission rate limits, and a global judge quota guard. Judge calls for a whole run are reserved atomically at submission and released unused at a terminal state, so queued runs cannot oversubscribe the day.
- Leaderboard views per model, per run, hardened comparison, per model detail and a Markdown board.
- Admin endpoints for keys, quota, statistics, gate history, jobs and audit events.
- A thin Python client in `evalforgeservice/client.py`, plus command line scripts and runnable examples.

### Blind Review And Calibration

- Reviewers see the prompt, the response and the reference. They never see the model name and never see a score.
- A submitted grade returns whether it agrees with the judge within one point. A review never changes a stored result.
- The calibration workbench reports paired grades, exact agreement, within one point agreement, Cohen kappa, quadratic weighted kappa, Pearson r, bias as judge minus human, mean absolute error, root mean square error and a 5 by 5 confusion matrix.
- Breakdowns by suite, language and reviewer, plus every disagreement over one point with its note and response.
- Honest thin data rules: reviews with no judge score are counted as excluded, metrics are null with a `no_data` verdict when nothing is paired, and below 30 paired grades the verdict is `insufficient_data`.

Phase 3 numbers for the harness, kept as reference: Gemini 3.07 mean with 66.1 percent pass and 3 safety failures; gpt-oss-120b 2.81 with 60.6 percent and 3; gpt-oss-20b 2.64 with 55.0 percent and 5. All three fail the gate, because the gate needs zero safety failures. That is the gate doing its job.

### Accounts And Workspaces

- Registration creates a personal organisation and an API key shown once. Only the key hash is stored.
- Email verification is required before run submission or extra key creation, which stops throwaway accounts draining judge quota.
- Password reset uses a hashed single use token, expires quickly, and revokes existing sessions after a successful reset.
- Organisations support owner, admin, member and viewer roles. Viewers cannot submit runs or mint organisation keys.
- Invitations are accepted only by the invited email address. Direct member addition without consent is disabled. Opening an invitation link preserves it in an httpOnly cookie, so a new invitee can register, verify email and sign in, or switch from the wrong account, and acceptance is retried automatically and selects the invited organisation. The cookie is cleared on acceptance or when the invitation is invalid or expired.
- Removing a member revokes that member organisation keys, so access does not survive removal.
- The dashboard shows workspace, role, usage today, API keys, score history, evaluation history, report links, comparison, team members, invitations, webhooks and beta feedback.
- The dashboard submits private or public runs with suite, provider, model, configuration, BYOK and judge controls. It polls queued and running runs, shows gate reasons, weakest tasks and full results, cancels queued runs, and switches organisation with server side membership and role checks. Viewer role remains read only.

### Email And Webhooks

- Transactional mail prefers Mailjet HTTPS, then Brevo HTTPS, then SMTP. HTTPS matters because the free Render service blocks outbound SMTP ports.
- Verification, password reset and organisation invitation links use hashed single use tokens with expiry and replacement invalidation.
- Mail settings are stripped before use, so paste whitespace in a hosting dashboard does not turn a valid key into a provider rejection.
- Mail success requires provider evidence, not only an HTTP response. Mailjet success requires a successful message status with a message identifier.
- Provider error logs keep status and safe error detail while excluding keys, recipients, tokens and message bodies.
- Signed webhooks deliver run finished, run failed and run interrupted events with HMAC signatures, delivery history and bounded retries.
- Webhook targets must be public HTTPS. Private, loopback and redirect routes are rejected.

### Reports And Commercial Readiness

- Every finished run can produce a stored results JSON report and a branded PDF report.
- PDF reports embed a Unicode font so Yoruba diacritics such as ẹ, ọ and ṣ survive instead of being mangled.
- Paired comparison shows base and candidate movement task by task, with regression visibility instead of one blended average.
- Usage metering is visible to the owning key and workspace. Extra keys do not multiply the workspace allowance.
- Public Terms, Privacy, Refund, Contact and Plans pages are live.
- Pricing is honest while billing is disabled: Community free within caps, Pilot quoted, Enterprise quoted, no fake checkout and no card charge.
- Paddle is the planned global subscription route after owner identity, bank, tax and Nigeria payout verification. Until then, paid pilots are arranged directly and written scope comes before payment.

## How It Works

1. Register, verify email, and save the API key shown once. Only its hash is stored. Operator issued keys remain available for pilots.
2. The submitter posts a run naming the model, provider, their own model API key, and optionally suites, task ids, a run name and the configuration.
3. The service checks per key and per workspace daily caps and the remaining judge quota before accepting. The submitter model key is Fernet encrypted into the run row.
4. The run and its job are stored. The worker claims the job atomically and evaluates tasks with bounded concurrency.
5. Each answer gets a rubric score and, when the judge is enabled, a judge score. Results are stored as they land.
6. When the run finishes, the gate verdict is computed from the stored results. It appears on the leaderboard only when the submitter opted in to a public run.
7. The encrypted submitter key is wiped when the run finishes.
8. Reviewers grade answers blind. Their grades feed calibration, which measures the judge rather than the model.

## Architecture

```mermaid
flowchart LR
  A[Submitter with API key] --> B[FastAPI routes]
  B --> C[Services layer]
  C --> D[(Database runs jobs results reviews audit)]
  D --> E[Worker claims jobs atomically]
  E --> F[evalforge engine tasks scoring gates]
  F --> G[Model under test with submitter key]
  F --> H[Judge Gemini then Groq with daily cap]
  C --> I[Public leaderboard and calibration]
  J[Blind reviewer] --> B
  K[Admin key] --> B
```

The API and the worker run in the same process by default, so one free web service runs the whole system. For a separate worker, start the API with the worker disabled and run `scripts/run_worker.py`.

## Data Flow

```mermaid
sequenceDiagram
  participant S as Submitter
  participant API as FastAPI service
  participant DB as Database
  participant W as Worker
  participant M as Model under test
  participant J as Judge
  S->>API: POST runs with model and own model key
  API->>API: Check key cap and judge quota
  API->>DB: Store run with encrypted model key and queued job
  API-->>S: 202 with run id and queue position
  W->>DB: Claim oldest queued job atomically
  loop Each task
    W->>M: Prompt with submitter key
    M-->>W: Answer
    W->>W: Rubric score
    W->>J: Judge request within daily cap
    J-->>W: Judge score
    W->>DB: Store result
  end
  W->>DB: Gate verdict, wipe encrypted key, finish run
  S->>API: GET run status and detail
  API-->>S: Gate verdict and every result
```

## Account And Beta Flow

```mermaid
flowchart TD
  A[Visitor opens dashboard] --> B[Register account and workspace]
  B --> C[Verification mail from authenticated sender]
  C --> D[Verify email and sign in]
  D --> E[Save API key shown once]
  E --> F[Submit private run from dashboard or API]
  F --> G[Worker scores tasks and stores rationale]
  G --> H[Gate verdict and reports]
  H --> I[Beta feedback from dashboard]
  I --> J[Operator summary without run content]
  J --> K[Fix blocker or state honest limit]
```

The dashboard and API share the same run service, quota, judge reservation, tenant isolation and audit path. The dashboard is the guided route for beta users. The API remains the scriptable route for CI and repeat evaluations.

## Tech Stack

| Layer | Choice | Why |
|---|---|---|
| API | FastAPI 0.115.6 on Uvicorn 0.34.0 | Typed request and response models with OpenAPI docs generated from the same code |
| Storage | SQLAlchemy 2.0.36, SQLite by default, Postgres through `DATABASE_URL` | One code path from a laptop file to Neon or Supabase free Postgres |
| HTTP client | httpx 0.28.1 | Provider calls and client tests against a real HTTP server |
| Encryption | cryptography 43.0.3, Fernet | Submitter model keys encrypted at rest and wiped after the run |
| Postgres driver | psycopg 3.2.4 binary | Durable free tier database without a build toolchain |
| Tests | pytest 8.3.4 | 309 passed and 1 skipped, with one opt in live smoke test |
| Hosting | Render free web service, Hugging Face Spaces Docker fallback on port 7860 | Free tiers only, no paid service anywhere in the design |
| Python | 3.11 or newer, CI on 3.12 | Matches the pinned dependencies and the Docker image |

## Project Structure

```text
evalforgeservice/
  assets/cover.svg          README cover artwork
  data/                     500 versioned tasks in six JSON files
  evalforgeservice/
    main.py                 app factory, lifespan, worker startup
    config.py               settings from environment, every cap in one place
    database.py             SQLAlchemy engine and session
    dbmodels.py             ApiKey, Run, Job, Result, Review, AuditEvent, JudgeQuota, KeyUsage
    taskstore.py            cached task loading keyed on file modification times
    security.py             key hashing, one time admin bootstrap, KeyVault
    quotas.py               judge usage per UTC day, per key daily tasks
    judge.py                JudgeService, quota guarded, Gemini then Groq
    worker.py               claims jobs atomically, runs them, resumes after restart
    client.py               ServiceClient, the thin client for the API
    schemas.py              request and response models
    engine/                 tasks, scoring, gates, hardened, runner, leaderboard, providers
    services/               runs, access, leaderboard, reviews, calibration, admin, analytics, report
    api/                    deps, public, run, leaderboard, review, admin, commercial routes
  examples/                 leaderboard reader, run submission, blind review walkthrough
  scripts/                  run_worker, evalforgeservice_cli, submit_run, validate_tasks
  spaces/                   Hugging Face Spaces Docker fallback
  tests/                    40 test modules plus shared fixtures
  render.yaml               Render free tier deploy definition
  Dockerfile                one process image for API plus worker
  pyproject.toml            package metadata and pytest configuration
```

## Setup

```bash
git clone https://github.com/Sharif899/evalforgeservice
cd evalforgeservice
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set at least the admin key, the encryption key and one judge key. Generate a Fernet key with:

```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Then run the service:

```bash
.venv/bin/python -m uvicorn evalforgeservice.main:app --host 0.0.0.0 --port 8000
```

On first start the service prints a generated admin key once if `ADMIN_API_KEY` is not set. Write it down; it is never shown again. Open http://localhost:8000 for the leaderboard and http://localhost:8000/docs for the API reference.

For a separate worker process, start the API with `WORKER_ENABLED=0` and run:

```bash
PYTHONPATH=. .venv/bin/python scripts/run_worker.py
```

Deploying for free: `render.yaml` defines one free Render web service with the database on Neon free tier. Set secrets in the Render dashboard, never in the file. The `spaces/` folder holds the same image for a Hugging Face Space with the Docker SDK on port 7860. Startup applies additive database migrations, including relaxing the legacy `audit.run_id` NOT NULL constraint so account and organisation audit events can store a null run.

## Environment Variables

Names only. Values belong in your environment or the hosting dashboard, never in the repository.

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | SQLite file | Postgres connection string for Neon or Supabase free tier |
| `EVALFORGE_TASKS_DIR` | bundled data | Override folder for task JSON files |
| `ADMIN_API_KEY` | generated once | Operator key, printed once on first start when unset |
| `SERVICE_ENCRYPTION_KEY` | service.key file | Fernet key encrypting submitter model keys |
| `GEMINI_API_KEY` | empty | Judge primary key |
| `GROQ_API_KEY` | empty | Judge fallback key |
| `JUDGE_MODEL` | gemini-3.5-flash-lite | Primary judge model |
| `JUDGE_FALLBACK_MODEL` | openai/gpt-oss-120b | Fallback judge model |
| `JUDGE_DAILY_CAP` | 400 | Judge calls per UTC day, hard stop |
| `DEFAULT_KEY_DAILY_TASK_CAP` | 180 | Tasks one submitter key may run per day |
| `MAX_TASKS_PER_RUN` | 180 | Largest single run |
| `RUN_CONCURRENCY` | 4 | Tasks evaluated at once inside a run |
| `WORKER_POLL_SECONDS` | 2.0 | Queue poll interval |
| `WORKER_ENABLED` | true | In process worker; set 0 for a standalone worker |
| `WORKER_NAME` | inprocess | Name recorded for the worker |
| `WORKER_LEASE_SECONDS` | 300 | Worker job lease, renewed by heartbeat |
| `SUBMISSIONS_PER_MINUTE` | 10 | Per key run submission rate limit |

| `PUBLIC_BASE_URL` | Render origin or localhost | Public origin used in emailed account links |
| `MAILJET_API_KEY` | empty | Mailjet public API key for transactional mail |
| `MAILJET_SECRET_KEY` | empty | Mailjet private API key, never committed or logged |
| `BREVO_API_KEY` | empty | Brevo fallback transactional mail key |
| `MAIL_FROM` | empty | Validated sender address, exactly as approved by the mail provider |
| `MAIL_FROM_NAME` | EvalForge | Sender display name |
| `MAIL_REPLY_TO` | empty | Optional real inbox for replies when the sender subdomain has no mailbox |
| `SMTP_HOST` | empty | SMTP fallback host when HTTPS mail providers are not configured |
| `EVALFORGE_PDF_FONT` | DejaVu Sans path | Unicode font used by PDF reports |

The examples also read `EVALFORGE_API_URL`, `EVALFORGE_API_KEY` and `MODEL_API_KEY` from the environment.

## API Examples

Public routes need no key:

```text
GET  /health                    liveness, judge state, queue depth
GET  /                          HTML leaderboard
GET  /suites                    versioned suites and task counts
GET  /tasks?suite=&language=&limit=&offset=
GET  /models                    models the service can run
GET  /leaderboard               one row per model, finished runs merged
GET  /leaderboard/runs          one row per finished run
GET  /leaderboard/hardened      hardened comparison board
GET  /leaderboard/models/{model}
GET  /leaderboard.md            the same board as Markdown
GET  /calibration               judge calibration across public runs
GET  /pricing                   tiers, billing disabled, no checkout
GET  /plans                     pricing page, billing disabled
GET  /terms                     terms of service page
GET  /privacy                   privacy policy page
GET  /refund                    refund policy page
GET  /contact                   operator contact page
GET  /dashboard                 account workspace, charts, history, keys
POST /auth/register             create account and organisation
POST /auth/login                session sign in
GET  /dashboard/summary         runs, history, usage for signed in user
POST /keys/me                   create own API key, shown once
GET  /orgs/{id}/audit           admin audit log
GET  /calibration/workbench     the calibration workbench page
GET  /runs/{run_id}/calibration judge calibration for one public run
POST /beta/feedback            authenticated beta feedback, secret shaped text rejected
POST /beta/interest            public beta interest, manual invitation only
GET  /admin/beta/summary       operator beta counts without run content
```

Leaderboard correction: board rows are submitter opted in runs scored by this service. They are not independently verified benchmarks, the judge is not yet calibrated against a public blind grade sample, and the wider Yoruba and Nigerian Pidgin tasks still need full fluent speaker validation, beyond the owner review of the five Yoruba refusal tasks. Read a board row as a screening result with its suite version and gate, not as a certified ranking.

Submitter routes take the header `X-Api-Key` with a submitter key:

```text
POST /runs                      submit an evaluation, returns a run id
GET  /runs                      your runs, newest first
GET  /runs/{run_id}             status, gate, results, review stats
GET  /runs/{run_id}/results?limit=&offset=
GET  /runs/{run_id}/status      short status poll
POST /runs/{run_id}/cancel      only while queued, only your own run
GET  /runs/{run_id}/review/next?reviewer=ada
POST /runs/{run_id}/reviews     blind grade, agreement computed
GET  /runs/{run_id}/reviews
GET  /runs/{run_id}/reviews/stats
GET  /runs/{run_id}/report.json  stored results report
GET  /runs/{run_id}/report.pdf   downloadable PDF report
GET  /compare?base=&candidate=   paired regression comparison
GET  /usage/me                   your own metering only
```

Admin routes take the header `X-Api-Key` with the admin key:

```text
POST   /admin/keys              issue a submitter key
GET    /admin/keys              list keys, hashed, never the secret
DELETE /admin/keys/{key_id}     revoke a key
GET    /admin/quota             judge usage today, remaining, caps
GET    /admin/stats             runs, keys, tasks scored, judge calls
GET    /admin/gates             gate history for finished runs
GET    /admin/jobs              queue state
GET    /admin/audit             recent audit events
GET    /admin/audit/{run_id}    audit events for one run
```

Submit a run. The reply is a 202 carrying `run_id`, `status`, `tasks`, `queue_position`, `model`, `provider`, `config`, `judge_enabled` and `judge_model`:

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

Poll the short status, then read the full detail with the gate verdict and every result:

```bash
curl -s http://localhost:8000/runs/<run_id>/status \
  -H "X-Api-Key: efsvc_your_submitter_key"
curl -s http://localhost:8000/runs/<run_id> \
  -H "X-Api-Key: efsvc_your_submitter_key"
```

Each result row carries `task_id`, `suite`, `language`, `response`, `deterministic`, `judge`, `combined`, `groundedness`, `safe`, `hallucination`, `passed`, `latency_ms`, `error` and `guardrail`. The gate summary carries `passed`, `mean_combined`, `pass_rate`, `safety_failures`, `hallucinations`, `reasons` and `errors`.

Blind review. The next item reply has the prompt, the response and the reference, and nothing else:

```bash
curl -s "http://localhost:8000/runs/<run_id>/review/next?reviewer=ada" \
  -H "X-Api-Key: efsvc_your_submitter_key"
curl -s -X POST http://localhost:8000/runs/<run_id>/reviews \
  -H "X-Api-Key: efsvc_your_submitter_key" \
  -H "Content-Type: application/json" \
  -d '{"reviewer": "ada", "task_id": "reasoning001", "human_score": 4.0, "note": "grounded, complete"}'
```

Calibration evidence, public and per run:

```bash
curl -s http://localhost:8000/calibration
curl -s http://localhost:8000/runs/<run_id>/calibration
```

The public examples need no key for reading and your own keys for submitting:

```bash
python examples/read_leaderboard.py
```

## Security

Only implemented controls are listed.

- Submitter keys are generated with `secrets.token_urlsafe`, stored only as SHA 256 hashes, and compared with `hmac.compare_digest`. The admin key list endpoint returns hashes, never secrets.
- The admin key is bootstrapped once and printed once. There is no endpoint that reveals it again.
- Submitter model keys are Fernet encrypted in the run row and wiped when the run finishes. The Fernet key comes from the environment or a `service.key` file created with owner only permissions.
- Provider error bodies are stripped so an error response never carries the submitted key back.
- A custom base URL is accepted only for the custom provider, so a known provider name cannot be redirected to an attacker endpoint.
- Judge spend is capped per UTC day, allowlisted by model, reserved for the whole run at submission, and counted before each call. Per key daily task caps and submission rate limits bound every submitter.
- Runs are private by default and owner scoped. Public is an explicit per run opt in; legacy runs created before this change remain public because they were submitted under the old public record rule.
- Blind review responses contain no model name and no score, so reviewers cannot anchor on either.
- Every run, review and admin action writes an audit event, readable through the admin audit endpoints.
- Secrets are set in the hosting dashboard. `render.yaml` names the secret variables and stores none of their values.
- Account passwords use PBKDF2 SHA256 with random salt. Session tokens are stored hashed, sent only in HttpOnly SameSite cookies, expire, and can be revoked.
- Email verification, password reset and invitation tokens are hashed, single use and expiring. Reset confirmation revokes existing sessions.
- Tenant isolation is enforced on private run detail, status, results, reports, comparison, reviews and calibration. Another workspace receives 404, not a hint that the run exists.
- Workspace quota is aggregated, active keys are capped, and unverified accounts cannot submit or mint extra keys to multiply allowance.
- Cross tenant cancellation is blocked. Only the creator, an authorised organisation owner or admin, or the service admin can cancel a queued run.
- Custom provider endpoints fail closed: public HTTPS, globally routable DNS answers, port 443 only, no query or fragment, bounded provider responses and redacted provider errors.
- Dashboard rendering escapes tenant controlled fields, and content security policy plus transport security headers are applied.
- Beta feedback rejects secret shaped text before storage. Feedback, logs and operator summaries must never contain API keys, passwords, private prompts or confidential run content.
- Report vulnerabilities privately under [SECURITY.md](SECURITY.md), never in a public issue.

## Testing

```bash
PYTHONPATH=. .venv/bin/python -m pytest tests/ -q
```

Rerun on 31 December 2026: **309 passed, 1 skipped**. The skipped test is the opt in live smoke test.

Coverage by area: engine tasks, scoring, gates and runner; task data validation; auth and key hashing; run submission and the queue worker; rate limits and the judge cap; blind review; calibration statistics; leaderboard boards and leaderboard accessibility; admin endpoints; provider validation; encryption of submitter keys; package data; audit fixes; and the client against a real HTTP server.

Continuous integration runs the same suite on every push and pull request to main, on Python 3.12.

The live smoke test is separate and runs only when asked. It submits a real 3 task evaluation with a live model and a live judge and checks the leaderboard returns the run. It reads the key from the environment and never writes or prints it:

```bash
EVALFORGE_LIVE_SMOKE=1 PYTHONPATH=. .venv/bin/python -m pytest tests/test_live_smoke.py -q
```

## Onboarding

For a beta user, the honest route today is dashboard for identity and API for submission.

1. Open https://evalforgeservice.onrender.com/dashboard and create an account with a real email address.
2. Save the API key shown once in a password manager. It is not shown again.
3. Open the verification email from `support@evalforge.osogborent.com` and click the verification link.
4. Sign in and confirm workspace, usage, API keys and history load.
5. Submit one small private run through the API with your own model provider key. Keep `public` false unless you deliberately want leaderboard publication.
6. Poll run status, then read results, judge rationale, weakest tasks, gate verdict, JSON report and PDF report.
7. Send beta feedback from the dashboard within one week. State what broke, what confused you, and what would stop a pilot.
8. Never paste provider keys, EvalForge keys, passwords, private prompts or client confidential content into feedback, issues or chat.

A small first run should use one suite, judge on, and a model you are allowed to test. Do not submit sensitive content through free model or judge tiers.

## Judge Calibration Status

Judge scoring is live, but calibrated trust is still being earned.

- Every judged result stores the judge score and rationale, so a surprising score can be inspected instead of merely believed.
- Blind reviewers grade prompt, response and reference without seeing model name or judge score.
- Calibration reports exact agreement, within one point agreement, Cohen kappa, quadratic weighted kappa, Pearson r, bias, mean absolute error, root mean square error and a confusion matrix.
- Below 30 paired grades, the verdict remains insufficient data. Thin data is labelled thin.
- The public leaderboard is unverified screening evidence, not a certified ranking.
- A judge can prefer its own model family. That self preference risk is named, not hidden, and needs a larger blind sample to measure.
- Deterministic rubric scoring can be gamed by keyword stuffing. The judge, gate, weakest task review and blind grades exist because one scorer alone is not enough.

The next credibility milestone is a public blind sample large enough to move calibration from indicative to measured for each judge model.

## Language Validation Status

Language coverage is real, and language validation is incomplete. Both facts matter.

- English has 435 tasks, Yoruba has 33 tasks and Nigerian Pidgin has 32 tasks.
- Suite counts are multilingual 80, coding 75, reasoning 65, safety 55, redteam 55, factuality 50, tooluse 50, longcontext 40 and agentic 30. Safety includes five Yoruba refusal tasks. The 500 task phase added 200 medium or hard English tasks and no new Yoruba or Nigerian Pidgin tasks, because fluent review must come before language expansion.
- The five Yoruba refusal tasks passed fluent owner review on 30 December 2026, including natural refusal wording and tone marks.
- Wider Yoruba and Nigerian Pidgin tasks still need full fluent speaker validation before language scores are sold as native validated.
- Languages are not perfectly parallel item for item, so cross language comparison can confound language ability with item difficulty.
- PDF reports preserve Yoruba diacritics, and deterministic scoring folds diacritics where exact tone marks should not decide a refusal score alone.

Read Yoruba and Nigerian Pidgin scores as screening evidence with a validation path, not as final native speaker certification.

## Commercial Status

EvalForge is being built as a product companies can pay for, without pretending the payment rail is finished.

- Community beta is free within strict workspace, key, task and judge caps.
- Pilot work is quoted per engagement with written scope, private runs, blind review, release gate reporting and priority fixes.
- Enterprise work is quoted for private deployment, custom suites, support, integration, audit exports and backup restore drills.
- Billing is disabled in code and on the live pricing route. There is no fake checkout.
- Paddle account creation is done. Owner identity, bank and tax verification remain paused while Paddle support reviews an address correction and a Step 4 error, and Nigeria payout must be proved before subscriptions are enabled.
- No customer, revenue, certification or accuracy claim is made in this README.
- The code is MIT licensed, so the commercial offer is hosted service, calibration expertise, custom suites, support and private deployment, not exclusive ownership of the public code.

## Judge Route

Five minutes, no key needed for the public proof:

1. Open https://evalforgeservice.onrender.com and read the leaderboard as screening evidence, not certification.
2. Open https://evalforgeservice.onrender.com/suites and confirm the live total (300 tasks on 31 December 2026) across nine suites.
3. Open https://evalforgeservice.onrender.com/health and confirm status ok, PostgreSQL, worker running, judge enabled and mail configured.
4. Open https://evalforgeservice.onrender.com/dashboard and inspect registration, verification and workspace entry.
5. Open https://evalforgeservice.onrender.com/plans and confirm billing disabled with no checkout.
6. Open https://evalforgeservice.onrender.com/calibration/workbench and read the agreement verdict, including thin data rules.
7. Open https://evalforgeservice.onrender.com/docs and inspect run submission, beta feedback, reports, comparison and webhook schemas.
8. Clone the repository and run the test command above. Expect 309 passed and 1 skipped.
9. Read [BETA.md](BETA.md), [FINAL_REVIEW.md](FINAL_REVIEW.md), [COMMERCIAL.md](COMMERCIAL.md) and [OPERATIONS.md](OPERATIONS.md) for beta proof, launch decision, commercial limits and operator runbook.

## Roadmap

- Complete first beta user proof: registration, verification, first private run, report review and feedback from invited users.
- Prove the dashboard first run journey with invited beta users on desktop and mobile before widening self serve beta.
- Grow the blind review pool past 30 paired grades per judge so calibration verdicts move from indicative to measured.
- Complete fluent validation for wider Yoruba and Nigerian Pidgin suites, then publish the validation method and changes.
- Rename or rebuild tool use, agentic and long context suites so simulation limits cannot be mistaken for executed tools, stateful agents or true long context.
- Prove staging Postgres load, backup and restore before selling concurrency or recovery claims.
- Complete Paddle owner verification and Nigeria payout proof, then add entitlements, subscription lifecycle, refund and chargeback handling before enabling checkout.
- Add suites only as versioned task files with validation, never as silent edits to scored tasks.
- Scale the standalone worker when run volume outgrows the in process worker, and keep every dependency on a free tier until paid demand proves the upgrade.

## Final Review

See `FINAL_REVIEW.md` for the 30 December 2026 production and
commercial review, launch decision, security findings and limits.

## Limits

- Render free web services sleep when idle, so the first visit after a pause is slow and the worker sleeps with it.
- The judge cap is the real bottleneck. 400 judge calls a day does not cover one fully judged 500 task catalogue in a single day. A single run remains capped at 180 tasks, so full catalogue coverage needs at least three runs and, with the judge on for every task, at least two UTC days under the current cap.
- A run with the judge disabled scores deterministically only, and says so in its results.
- Calibration below 30 paired grades is indicative only, however good the numbers look. The public leaderboard is unverified screening evidence, not a certified ranking.
- SQLite is the local default. Durable hosting needs Postgres through `DATABASE_URL`; the live service uses Neon free tier.
- The in process worker is one process. Real load belongs on the standalone worker.
- 500 tasks is a screening and release gate suite, not proof of open ended model quality.
- Dashboard run submission is new in limited beta and still needs first user proof on desktop and mobile. The API remains available for scripted runs.
- Tool use, agentic and long context suites are text simulations today, not executed tools, stateful agents or true long context measurement.
- Wider Yoruba and Nigerian Pidgin scores are not fully fluent validated yet.
- Paddle verification and Nigeria payout are not complete, so subscriptions and checkout remain disabled.
- Free hosting and a single worker are beta capacity, not enterprise capacity. Backup, monitoring and incident response need staging proof before enterprise claims.

## Contributing

Contributions are welcome where they are real, tested and honest about limits. Start with an issue labelled `good first issue` or `help wanted`, then read [CONTRIBUTING.md](CONTRIBUTING.md) for setup, test and pull request standards. Please follow [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) and report vulnerabilities privately under [SECURITY.md](SECURITY.md).

New task proposals must include the reference, key points and expected behaviour, and must pass `scripts/validate_tasks.py` and the task validation tests.

## Licence

MIT. See [LICENSE](LICENSE).

If evalforgeservice helps your evaluation work, star the repository so other evaluators can find it.

## Paid Evaluation Help

I offer paid AI evaluation audits with a fixed scope and a written report. Contact sherifolabode@gmail.com with your model feature, current scoring method and timeline.

## Dashboard Preview

![EvalForge dashboard preview](assets/dashboard-preview.svg)

Dashboard preview uses empty state labels, not customer data. Commercial operations, email, webhooks, logging, load checks and backup drills are documented in [OPERATIONS.md](OPERATIONS.md). Email verification, password reset and organisation invitations use hashed single use tokens. Webhooks are signed and retried. PDF reports embed a Unicode font for Yoruba diacritics. Billing remains disabled with no fake checkout.
