# EvalForge Operations

## Email verification, reset and invitations

Set `PUBLIC_BASE_URL` to the public HTTPS origin. Configure a real
SMTP provider with `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`,
`SMTP_PASSWORD`, `SMTP_FROM` and `SMTP_STARTTLS`. When SMTP is not
configured the API says `email_sent: false`; it never pretends mail
was delivered. Verification links expire in 24 hours, password reset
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
migration for webhook secrets and in flight BYOK keys. Keep SMTP,
database, judge and encryption secrets in the host secret store.
Review organisation audit events, failed webhook deliveries and
auth rate limit events. Email verification does not by itself prove
identity for enterprise procurement; use organisation contracts and
admin review for paid pilots.
