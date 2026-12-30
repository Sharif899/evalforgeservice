# EvalForge Commercial Readiness

Audit date: 30 December 2026. Scope: `Sharif899/evalforge` (core
engine) and `Sharif899/evalforgeservice` (hosted service, live on
Render with Neon Postgres). This document states what is real today,
what was added in the commercial slice, and what still blocks a
serious enterprise sale. Nothing here claims customers, revenue,
certification, or accuracy that has not been measured.

## What exists and works

Core engine: versioned task suites (180 tasks), deterministic rubric
plus LLM judge scoring, release gates, hardened safety layer, blind
human review records, SQLite store with audit log, CLI, leaderboard,
live baseline results from real model runs. Local test run during
this audit: 71 passed before the analytics addition.

Hosted service: FastAPI API, API keys stored as hashes, admin and
submitter roles, per key daily task caps, judge daily quota, queued
worker with job records, BYOK model keys Fernet encrypted and wiped
after the run, blind review and calibration endpoints, public
leaderboard, audit endpoints. Live health on 30 December 2026:
status ok, Postgres, worker running, judge enabled. Test count rerun
30 December 2026 after the private run slice: 214 passed, 1 skipped.

## Relationship between the repositories

The service carries its own copy of the engine under
`evalforgeservice/engine/` (tasks, scoring, gates, runner,
leaderboard, hardened, providers). The core repo is the reusable
engine and research record; the service is the hosted product.
Duplication is real technical debt: a scoring fix must land twice.
Recommended direction, needing owner approval because it changes
packaging: publish the core as a versioned package and have the
service depend on it, keeping service only code (auth, quotas,
worker, API) in the service repo. Until then, analytics added in
this slice was added to both repositories to keep parity.

## Added in this commercial slice

- Wilson 95 percent confidence intervals on pass rates, per suite
  and per language breakdowns (`services/analytics.py`, core
  `evalforge/analytics.py`).
- Paired run comparison with regression and improvement detection
  on shared task ids: `GET /compare?base=...&candidate=...`.
- Professional run reports from stored results only:
  `GET /runs/{id}/report.json` and `GET /runs/{id}/report.pdf`
  (real PDF generated with the standard library, no new dependency,
  works on free tiers).
- Own key usage metering: `GET /usage/me` shows a key only its own
  cap, today usage, remaining tasks, and 30 day history.
- Honest pricing: `GET /pricing` states billing is not enabled.
  No fake checkout, no simulated subscription.
- Security headers and request ids on every response:
  nosniff, frame denial, no referrer, restricted permissions policy.
- Owner scoped private runs by default with public opt in, private
  runs excluded from boards and global calibration, idempotent
  submission, per key submission rate limit, bounded inputs, judge
  model allowlist, whole run judge reservation, judge rationale
  stored per result, and a worker lease with heartbeat.

## Blocking gaps before enterprise sale

1. Tenant isolation, partly closed. Runs are now private by
   default and owner scoped by API key, with public opt in. There
   are still no user accounts, organisations, team workspaces, or
   role based access beyond admin/submitter, which enterprise sale
   still requires.
2. Billing. No payment provider is integrated. Free tier rule: no
   card backed signup without explicit approval. A provider choice
   (and Nigeria payout route) must be approved before any billing
   code is written. Usage metering exists; charging does not.
3. Judge calibration proof. Calibration endpoints exist, but public
   paired human grades are still near zero, so judge accuracy must
   not be marketed until blind grades exist.
4. Yoruba and Nigerian Pidgin benchmarks need fluent speaker
   validation before being presented as verified. Open issue and
   draft PR 13 already track the Yoruba refusal tasks.
5. Reliability. Single worker thread in the API process on a free
   tier; no load test, no backup restore drill, no uptime claim.
   Enterprise deployment needs a separate worker, managed Postgres
   backups with a tested restore, and concurrency limits measured
   under load.
6. Licensing. Both repositories are MIT. Anyone may reuse the code,
   including commercially, with attribution. The business therefore
   sells hosted service, calibration expertise, custom suites,
   support, and private deployment, not exclusive code. Changing
   the licence for future versions is an owner legal decision and
   cannot revoke MIT grants already given.
7. Dependencies are pinned (FastAPI, Uvicorn, httpx, SQLAlchemy,
   cryptography, psycopg). Pins age; a scheduled dependency and
   vulnerability review is required before enterprise onboarding.

## Prioritised plan

Phase A, done in this slice: confidence reporting, comparison and
regression, PDF reports, usage metering, honest pricing, headers.

Phase B, partly done: private by default owner scoped runs.
Next with owner approval: organisations, user authentication
choice, role based access, audit log per organisation.

Phase C: billing provider approval, then subscriptions tied to the
existing metering; team workspaces; customer admin.

Phase D: load and concurrency testing, backup restore drill,
separate worker deployment guide, dependency review cadence,
fluent validation of Yoruba and Pidgin suites, public calibration
run with blind human grades.

## Pricing shape, not yet charged

Community free within caps. Pilot quoted per engagement, up to 200
reviewed cases with blind calibration and a release gate report.
Enterprise quoted per licence with private deployment, custom
suites, support, and audit exports. Prices are quoted by a human;
the API states billing is disabled.


## SaaS slice 30 December 2026

Accounts, sessions, organisations, RBAC, self service keys, dashboard charts and history, usage, compare, reports and org audit are implemented and tested. Billing remains disabled with no fake checkout until a provider and Nigeria payout route are approved.

## Commercial operations update

Email verification, password reset, organisation invitations, signed webhooks with durable retries, branded Unicode PDF reports, structured JSON logging, a bounded load checker and backup restore drills are implemented and tested. SMTP must be configured by the operator; without it the API reports mail not sent. Billing remains disabled until provider, tax and Nigeria payout approval. See OPERATIONS.md.
