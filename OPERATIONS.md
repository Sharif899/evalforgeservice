# EvalForge Operations

## Email verification, reset and invitations

Set `PUBLIC_BASE_URL` to the public HTTPS origin
(`https://evalforgeservice.onrender.com` in production, already in
`render.yaml`). If that variable is missing, blank or still a
localhost value on Render, the service falls back to the
`RENDER_EXTERNAL_URL` Render injects at runtime, so verification,
reset and invitation links never point at localhost from the
hosted service. An explicit non localhost `PUBLIC_BASE_URL` still
wins, which is how a custom domain takes over. Production mail uses the Mailjet HTTPS API: Render
free web services block outbound SMTP ports 25, 465 and 587, so
plain SMTP times out there even with correct credentials. Mailjet
free needs no card and no sending domain, 200 emails a day.
Operator steps: create the free Mailjet account, validate one
sender address by clicking the link Mailjet emails to it under
Account Settings, Senders and Domains, copy the API key and secret
key from Account Settings, SMTP and SEND API settings, then set
`MAILJET_API_KEY`, `MAILJET_SECRET_KEY` and `MAIL_FROM` (exactly
the validated sender) in the Render dashboard only, never in chat
or git. Brevo HTTPS (`BREVO_API_KEY`) remains a second route if
its phone verification ever completes. `GET /health`
then reports `mail_configured: true` without exposing any secret.
SMTP (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`,
`SMTP_FROM`, `SMTP_STARTTLS`) remains a fallback for hosts that
allow it; use port 2525 where the provider offers it. When no
provider is configured, password reset and resend verification
still return the same generic note as for an unknown account, so
they cannot enumerate accounts; the operator signal is the
`mail_failed` log line, never a claim that mail was delivered. Mailjet success also requires a real
message identifier in the response. A sandbox style success without
one is logged as `mail_failed` with `missing_message_id`, and other
Mailjet refusals log the safe error code, redacted error text and
related field so account or sender restrictions are diagnosable from
Render logs without exposing keys, recipients or message bodies.
Optional `MAIL_REPLY_TO` sets the Reply-To header on Mailjet,
Brevo and SMTP mail. Set it to a real inbox when `MAIL_FROM`
moves to an authenticated sending subdomain with no mailbox, for
example `support@evalforge.osogborent.com` sending with replies
routed to the operator Gmail. It accepts a bare address or
`Name <address>`; a malformed value is omitted rather than
breaking verification or reset delivery.
Mail keys, sender values and SMTP credentials are stripped of
surrounding paste whitespace at startup, so a stray space or
newline from a dashboard paste cannot turn a correct credential
into a provider 401. Whitespace only values count as unset.
Email proof after configuring:
register a fresh account, receive and click the verification link,
request and complete a password reset, sign in, submit a small
private run and read its results. Verification links expire in 24 hours, password reset
links in 1 hour and organisation invitations in 7 days. Tokens are
random, stored only as SHA256 hashes, invalidated when replaced and
single use. A password reset revokes every existing session.
Invitation acceptance requires signing in with the invited email.

## Webhooks

Organisation admins create HTTPS webhooks for `run.finished`,
`run.failed`, `run.interrupted` and `webhook.test`. Private,
loopback and non global destinations are rejected, redirects are
refused, and each delivery is stored with attempts and next retry.
Retries use bounded exponential backoff up to five attempts. The
secret is shown once and stored encrypted with the service vault.
Verify `X-EvalForge-Signature` as `sha256=` plus HMAC SHA256 of the
raw request body with that secret. Payloads contain run metadata
only, never prompts, answers, model keys or private results.

## Reports

PDF reports are branded and embed DejaVu Sans in the Docker image so
Yoruba diacritics such as ẹ, ọ, ṣ and tone marks survive. Set
`EVALFORGE_PDF_FONT` to another Unicode TTF when required. JSON is
the lossless report record.

## Logging

Application logs are structured JSON with event, request id, method,
path, status and duration. Query strings, passwords, tokens, API
keys and model keys are not logged. Set `LOG_LEVEL` as needed and
ship stdout to the host log collector. Alert on repeated
`mail_failed`, `webhook_delivery_failed`, `worker_job_failed` and
5xx `http_request` events.

## Load check

The bounded public endpoint checker makes no model or judge calls:

```bash
python scripts/load_test.py --base-url http://127.0.0.1:8000 --path /health --requests 200 --concurrency 20
```

Local drill on 30 December 2026: 200 health requests, concurrency
20, all 200, 98.4 requests per second, p50 88.12 ms, p95 1225.54 ms.
That is a local SQLite measurement, not a production capacity claim.
Repeat against staging Postgres before selling a concurrency limit.

## Backup and restore drill

SQLite online backup and restore check:

```bash
DATABASE_URL=sqlite:///./evalforgeservice.db python scripts/backup_restore.py --output backups/evalforge.db --restore-output backups/restored.db
```

Postgres backup uses `pg_dump` custom format. Restore only to an
explicit disposable target with `--restore-url`; the script never
guesses a production target. It prints a SHA256 checksum and byte
count, never the database URL. Run the drill on a schedule, keep
backups outside the application host, encrypt them at rest and test
restore before relying on them.

## Pricing and billing

`GET /pricing` remains honest: `billing_enabled: false`, no checkout
and no card charge. Community is free within caps. Pilot and
Enterprise are quoted directly until a billing provider, tax route
and Nigeria payout route are approved and implemented with real
entitlement tests.

## Security operations

Rotate `SERVICE_ENCRYPTION_KEY` only with a planned re encryption
migration for webhook secrets and in flight BYOK keys. Keep Brevo, SMTP,
database, judge and encryption secrets in the host secret store.
Review organisation audit events, failed webhook deliveries and
auth rate limit events. Email verification does not by itself prove
identity for enterprise procurement; use organisation contracts and
admin review for paid pilots.
