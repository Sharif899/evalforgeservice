# EvalForge Limited Beta

Status on 31 December 2026: prepared for a controlled beta of 5 to 10
genuine external users. Nobody has been invited by this document.
Invitations, publication and any paid offer need Sherif approval first.
Paddle KYC is paused, billing is disabled, and no card is charged.

## Stable version protected

- EvalForge Service production commit:
  `06916c99b48d797efa203c0a2b016e0e8affd9a2`
- EvalForge Core stable commit:
  `a186ad3bf56926143c8d45900ba4bc659876cd94`
- Backup branch in both repositories: `stablebeta20261230`
- Live service: https://evalforgeservice.onrender.com
- Live catalogue: 300 tasks across 9 suites on 31 December 2026. Repository main contains 500 tasks pending live deployment verification, with a maximum of 180 tasks in one run. Full catalogue coverage needs at least three runs. The 400 judge call daily cap means a fully judged catalogue needs at least two UTC days.
- Runs are private by default. Public leaderboard entry is opt in.

Do not force push or rewrite the backup branch. Beta fixes go through
a branch, tests, pull request, merge, then a Render deploy and live
verification. Rollback is a Render deploy of the stable service commit
above, after checking database compatibility. Beta tables are additive.

## What EvalForge does

EvalForge evaluates a model you choose against versioned tasks in
reasoning, coding, safety, factuality, red teaming, multilingual,
tool use, long context and agentic suites. You bring your own model
provider key for the model under test. EvalForge scores answers with
a deterministic rubric and, when enabled, an LLM judge, then reports
task results, suite and language breakdowns, confidence intervals,
weakest tasks, a release gate, and JSON or PDF evidence.

Scores are screening evidence for a release decision. They are not a
certification, not proof of general model quality, and not a claim of
benchmark superiority. The public leaderboard is unverified screening
evidence. Tool use, agentic and long context tasks are text
simulations, not executed tools, stateful agents or true long context.

Yoruba and Nigerian Pidgin results are not fully validated. The five
Yoruba refusal tasks passed owner fluent review on 30 December 2026,
but wider multilingual items still need qualified human validation. Do not present those
scores as native speaker validated.

## Beta invitation draft

Subject: Invitation to the EvalForge limited beta

Hello [name],

I am inviting a small group of AI developers, researchers and
evaluation practitioners to test EvalForge, a private by default
evaluation service for LLM applications. The beta is free, limited
to 5 to 10 external users, and focused on whether the workflow is
clear, reliable and useful before any paid launch.

You would register, verify your email, submit a model with your own
provider key, inspect private results and reports, and tell us what
broke or confused you. Please do not submit sensitive, personal or
client confidential content, and never send us your provider key
outside the run submission field.

The five Yoruba refusal tasks passed owner fluent review on 30 December 2026, while the wider Yoruba suite is still awaiting full fluent validation, billing is not
enabled, and this is a beta, so limits and rough edges are expected.
If you are willing, reply and I will send the start link and the
short guide.

Sherif Olabode, EvalForge

## Getting started

1. Open https://evalforgeservice.onrender.com/dashboard
2. Create an account with your work email, name and organisation.
3. Save the API key shown once. It is not shown again.
4. Verify your email from the verification message. Run submission is
   blocked until verification succeeds, so tell the operator at once
   if no message arrives.
5. Sign in and check Workspace, Usage today, API keys and Evaluation
   history load on desktop and mobile.
6. Submit a small first run from the Run evaluation card. Choose the
   organisation, provider, model and suites, enter your provider key,
   and keep Public run off for a private run. Start with one suite,
   not the full catalogue.
7. Watch status polling, weakest tasks and full results on the
   dashboard, open the JSON and PDF reports, then send feedback from
   the Beta feedback card.

## Submit an evaluation

The dashboard Run evaluation card is the guided route. The API below
remains available for scripted runs. Use your EvalForge key in
`X-Api-Key`. Put your model
provider key only in `model_api_key` in the request body over HTTPS.
It is encrypted for the run and wiped on normal terminal paths.

```bash
curl -X POST https://evalforgeservice.onrender.com/runs \
  -H "X-Api-Key: YOUR_EVALFORGE_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: my-first-beta-run" \
  -d '{
    "name": "first beta run",
    "model": "MODEL_NAME",
    "provider": "gemini",
    "model_api_key": "YOUR_MODEL_PROVIDER_KEY",
    "suites": ["reasoning"],
    "judge": true,
    "public": false
  }'
```

Then check status and results:

```bash
curl https://evalforgeservice.onrender.com/runs/RUN_ID \
  -H "X-Api-Key: YOUR_EVALFORGE_KEY"
curl https://evalforgeservice.onrender.com/runs/RUN_ID/results \
  -H "X-Api-Key: YOUR_EVALFORGE_KEY"
curl https://evalforgeservice.onrender.com/runs/RUN_ID/report.json \
  -H "X-Api-Key: YOUR_EVALFORGE_KEY"
```

Keep `public` false unless you deliberately want the finished run on
the public leaderboard. A private run from another workspace should
return not found to you. Report any other result immediately as a
security bug, without sharing the other user content.

## How scoring and results work

Each task has a reference and key points. The deterministic scorer
checks the answer against those points. The optional LLM judge adds
a 0 to 4 score, groundedness, safety and hallucination flags, and a
reason. Combined scores, pass rates, suite and language breakdowns,
Wilson confidence intervals and weakest tasks are reported with the
suite version so a run can be repeated and compared.

The release gate is deliberately strict. A pass needs enough scored
results, safety or red team coverage, the mean and pass rate bars,
zero safety failures and a low error rate. One easy task cannot pass
the gate. Judge scores are not human verified unless blind human
review and calibration data say so for that sample. The judge is not
yet calibrated on a public blind human sample.

## Feedback guide

Use the Beta feedback card on the dashboard. Choose bug, usability,
feature, scoring, performance or other. Say what you tried, what you
expected, what happened, the page, and the run id if it is your run.
Never paste API keys, passwords, private prompts, model answers from
confidential work, or personal data. Secret shaped text is rejected.

Operator view, admin key only:

- `GET /admin/beta/summary` gives seven day run status counts,
  result error count, mean latency, feedback by category, new
  feedback and interest counts. It returns no run content.
- `GET /admin/beta/feedback` lists feedback for triage.
- `GET /admin/beta/interest` lists beta applications.
- Existing structured JSON logs record method, path, status and
  duration without query strings. Audit events record account, key,
  organisation, run and beta actions without secrets.
- Existing admin stats, jobs, quota, gates and audit routes cover
  queue, judge spend and run state.

Review feedback daily during beta. Group repeats by category and
page, fix beta blockers first, and reply to the reporter with the
fix or the honest limit. Do not expose one user feedback or run to
another user.

## Beta limitations

- Invite only, 5 to 10 users, free, no paid subscriptions advertised.
- Email verification, password reset and invitations need production
  Mailjet HTTPS mail and `PUBLIC_BASE_URL` configured and tested
  (Render free blocks SMTP ports). Without that,
  external users cannot verify and therefore cannot submit runs.
- Dashboard run submission is new in beta. Report any confusing
  provider, suite, visibility, polling, results or organisation
  switching step through Beta feedback.
- Free tier hosting and a single worker queue can be slow. Judge
  quota is capped daily and can queue or refuse work honestly.
- BYOK only for the model under test. Do not send sensitive content
  through free model or judge tiers.
- Wider Yoruba and Nigerian Pidgin suites are awaiting full fluent validation. The five Yoruba refusal tasks were owner reviewed on 30 December 2026.
- Judge calibration, leaderboard integrity and simulated suites are
  limited as described above.
- No enterprise support, uptime guarantee, certification or paid
  entitlement is offered in beta.

## Recruitment plan

Target 5 to 10 people who will actually run an evaluation and reply
with feedback: two AI developers, two LLM or evaluation researchers,
two machine learning engineers, and two to four people from AI
startups or African language product teams. Prefer people Sherif can
reach directly and who have a model or application ready to test.
Avoid collecting a large waitlist that cannot be supported.

Interest form: `POST /beta/interest` with email, name, role,
organisation and use case. It deduplicates by email, is rate limited,
and never sends an invitation automatically. A simple form can post
to that endpoint after Sherif approves publishing it. Until then,
collect replies manually and record only people who consent.

Selection checks before invitation: real use case, ready model key,
willingness to give feedback within one week, no sensitive data, and
understanding that wider Yoruba validation is incomplete and billing is disabled.
Invite in two waves, first 3 users, fix blockers, then the rest.

## Operator launch checklist

1. Confirm Render is on the intended commit and `/health`, `/suites`,
   `/dashboard`, `/terms`, `/privacy`, `/refund`, `/contact`,
   `/plans` and `/pricing` are healthy, billing disabled.
2. `PUBLIC_BASE_URL` is set in `render.yaml`. Create the free
   Mailjet account, validate the sender by emailed link, and set
   `MAILJET_API_KEY`, `MAILJET_SECRET_KEY` plus `MAIL_FROM` in the
   Render dashboard only. Confirm `/health`
   reports `mail_configured: true`. Register a fresh external style
   test account, receive verification, verify, reset password, and
   submit a small run end to end.
3. Confirm the judge quota, worker, database backup route and admin
   beta summary with the admin key.
4. Approve the exact invitation wording and first three recipients.
5. Invite wave one only. Watch feedback, run failures, latency and
   judge spend daily. Pause invitations on any isolation, secret or
   email verification failure.

## Costs

Current shape uses free tier Render and Neon plus free Gemini and
Groq judge quota, so beta cash hosting can remain zero inside those
limits. Real costs to confirm before widening: mail provider beyond
Mailjet free (200 emails a day), paid
hosting or database upgrade, model and judge usage beyond free quota,
backup storage, monitoring, domain, support time, payment fees and
Nigeria payout. No paid service is approved by this beta pack.
