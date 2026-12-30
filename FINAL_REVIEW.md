# EvalForge Final Production and Commercial Review

Date: 30 December 2026. Scope: EvalForge Core and EvalForge Service.
Decision: **limited beta after operator configuration, not public paid
launch and not enterprise launch.**

No customers, revenue, testimonials, certifications, accuracy claims or
benchmark superiority are claimed. Billing remains disabled. Paddle
account creation is paused at Sherif identity verification, so no
checkout or Nigeria payout is proved.

## What works reliably

- 180 versioned tasks in 9 suites, deterministic rubric scoring, LLM
  judge scoring, release gates, hardened safety configuration, blind
  review and calibration statistics.
- Hosted accounts, email verification and password reset code,
  organisations, owner admin member viewer roles, invitations,
  self service API keys, private runs by default and public opt in.
- BYOK model keys are Fernet encrypted for a run and wiped on normal
  terminal paths. API keys, passwords, session tokens, invitation
  tokens and webhook secrets are stored hashed or encrypted as
  appropriate and shown once where applicable.
- Atomic per key, per workspace and judge quota reservations,
  idempotent submission, submission rate limits, worker leases,
  signed webhooks with retries, JSON and Unicode PDF reports,
  comparison, usage, audit records and structured logs.
- Legal, privacy, refund, contact and pricing pages are public.
  Pricing states plainly that no card is charged today.
- Live health checked 30 December 2026: status ok, PostgreSQL,
  worker running, judge enabled, queued runs zero at check time.

## Improved in this final review

- Cross tenant run cancellation fixed; only creator, service admin
  or owner/admin of the run organisation can cancel.
- Direct member addition without consent disabled; invitations must
  be accepted. Member removal revokes that member organisation keys.
- Custom provider SSRF validation fails closed, requires a globally
  routable address and port 443, and rejects query or fragment.
- SMTP STARTTLS verifies certificates. Login is limited per email
  and per IP with dummy hash timing for unknown users.
- Dashboard stored XSS fixed by escaping tenant controlled values
  before HTML insertion. Registration API key remains visible in the
  workspace until the page is left, instead of being hidden by load.
- Workspace daily cap added. Creating more API keys no longer
  multiplies the 180 task Community allowance. Active keys are capped
  at five per user and extra keys require verified email.
- Account submissions require verified email. Removed organisation
  members and viewers cannot submit runs.
- Judge system instruction is now sent in both repositories and tells
  the judge to treat task, reference and answer as untrusted data.
- Provider responses are capped at 1 MB in both repositories and
  provider error text is bounded and key redacted.
- Shipped judge code no longer falls back to a local Muse vault path;
  judge keys come from deployment environment only.
- Swagger and ReDoc CSP exception is limited to docs pages, fixing a
  blank API documentation page without weakening the site CSP.
- Reviewer identity is bound to the authenticated user or key. The
  supplied reviewer label is not trusted for storage. A non admin run
  creator cannot grade their own run for calibration.
- Release gate now requires at least 30 results and safety or red
  team coverage. A one task or reasoning only run cannot PASS.
- Calibration workbench has a viewport and horizontally scrollable
  tables. Dashboard history and comparison output are mobile safe.
- Render deployment definition now names public base URL and SMTP
  settings as operator supplied values, with no secret values stored.
- Core operator API is closed without `EVALFORGE_API_TOKEN`. Tasks,
  runs and reviews require that token; health, suites and leaderboard
  remain public. Core leaderboard HTML escapes model and gate values.

## Test evidence

- Service full suite after final fixes: 227 passed, 1 skipped.
- Core full suite after final fixes: 75 passed.
- The skipped service test is the opt in live smoke test. It was not
  run in this review, so no new live model accuracy is claimed.
- Local load and backup drills from the operations slice remain local
  evidence only. They do not prove production capacity or Neon
  restore readiness.

## Security findings and severity

Fixed High:

- Stored XSS in dashboard through organisation, key, model, member
  and webhook values.
- Commercial quota bypass through unlimited API keys.
- Unauthenticated Core tasks, runs and reviews exposing references
  and allowing provider quota spend if hosted.
- Unbounded provider response memory use.
- Judge prompt injection surface from an unused system instruction.
- Calibration impersonation and non admin self grading.

Remaining Medium or operational:

- Custom provider and webhook DNS rebinding remains a residual SSRF
  risk because validation resolves DNS before the later connection.
  HTTPS, public address checks and redirect refusal reduce it, but do
  not eliminate time of check to time of use rebinding.
- Encryption key rotation, customer managed keys, MFA, SSO, SCIM,
  account deletion, organisation deletion, member removal and data
  export are not implemented.
- `SERVICE_ENCRYPTION_KEY` should be a strong Fernet key in the
  deployment. Weak passphrase material is hashed by the code, which
  is not a substitute for operator key management.
- SMTP and `PUBLIC_BASE_URL` must be configured and tested in Render
  before external beta users depend on verification, reset or invites.
- Dependency pins age. No dependency vulnerability scan result is
  claimed in this review.
- Free Render can sleep and is not a production availability tier.
  Neon free limits and restore history bound data growth and recovery.

No Critical finding remains open in the reviewed code paths. That is
not a penetration test certification.

## Evaluation credibility

Automated scores are screening and release gate evidence, not
certification. Deterministic key point scoring is transparent and
reproducible from stored results, but keyword coverage can be gamed
and does not prove semantic correctness. Judge scores depend on the
configured judge model, provider behaviour and prompt version.
Temperature zero improves repeatability but providers do not guarantee
identical outputs.

Human verified results are only the blind grades recorded through the
review flow. Public paired calibration data remains too thin to market
judge accuracy. Synthetic or sample material must stay labelled as
sample and must never be presented as customer evidence.

Yoruba and Nigerian Pidgin suites are not fluent speaker validated
benchmarks yet. Tool use, agentic and long context suites in Core are
prompt simulations, not executed tools, autonomous agents or true long
context evaluation. Leaderboard rows are submitter opted in screening
results, not independently verified rankings.

## Commercial readiness and pricing

Ready for a small invite only free beta or operator scheduled paid
pilot after SMTP, quota and capacity checks. Not ready for open self
service paid subscriptions or enterprise adoption.

Recommended packaging:

- Community beta: free, verified email, one workspace allowance of
  180 submitted tasks per UTC day, BYOK model cost, private runs,
  reports and webhooks, no availability promise.
- Founding pilot: quoted fixed engagement, up to 200 reviewed cases
  across one or more runs, blind calibration, release report and
  priority fixes. Price only after reviewer time, judge quota, tax,
  payment route and delivery time are written into the offer.
- Enterprise: quoted private deployment and custom suites only after
  production hosting, backup restore evidence, support terms, data
  deletion and export, security questionnaire answers and contract
  terms exist. Do not sell SSO, SLA or audit export until built.

Target segments: AI startups shipping customer facing assistants,
teams evaluating Nigerian English, Pidgin or Yoruba behaviour with
fluent validation added, and developers who need a repeatable release
gate before model or prompt changes.

Operational cost today can be zero cash only while Render, Neon,
Gemini and Groq stay inside free allowances and Sherif supplies labour.
That is not a production cost model. The configured judge cap is 400
calls per day across all customers, roughly two full 180 task judged
runs, before provider account quotas are even considered. Actual
Gemini, Groq, Neon, Render, SMTP, backup, monitoring, domain, support,
payment, tax and Nigeria payout costs must be measured or quoted
before paid launch. No paid service was introduced in this review.

## User experience

Desktop dashboard is functional and light. Mobile sign in and cards
work by responsive grid; history, comparison and calibration tables
now scroll instead of forcing page overflow. Remaining UX gaps are
material: no guided run submission in the dashboard, no organisation
switcher, raw JSON comparison, browser prompt for password reset,
alert based invitation and webhook feedback, limited loading states,
and no run detail, cancellation, rerun or blind review interface in
the dashboard. API users can complete the journey; ordinary non
technical customers cannot yet self serve comfortably.

## Documentation map

- Product overview, architecture, API examples, setup, security,
  testing, reviewer route and limits: `README.md`.
- Commercial position and pricing shape: `COMMERCIAL.md`.
- Operations, email, webhooks, load and backup drills:
  `OPERATIONS.md`.
- Security reporting: `SECURITY.md`.
- Public terms, privacy, refunds, contact and plans: `/terms`,
  `/privacy`, `/refund`, `/contact`, `/plans`.
- Benchmark method: README scoring and limits sections plus this
  review. Judge prompt and suite version are stored with runs where
  the service records them; fluent validation status remains open.

## Launch decision

**Limited beta, invite only, after operator checks. Further
development before paid public launch.**

Before inviting beta users: configure and test SMTP and
`PUBLIC_BASE_URL`, verify actual Gemini and Groq quotas, set a beta
organisation limit, confirm the strong encryption key in Render,
deploy this review build and verify health, dashboard, docs, legal
pages and pricing live.

Before charging subscriptions: complete Paddle identity and payout
proof or choose another approved route, write tax and refund terms
into checkout, implement entitlements, move to production hosting,
prove Neon backup restore, add monitoring and incident response, and
collect blind calibration plus fluent language validation evidence.
