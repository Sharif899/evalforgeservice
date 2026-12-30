# Security Policy

## Supported version

Security fixes are applied to the current main branch and the live service. Older snapshots may not receive fixes.

## Report a vulnerability

Please report suspected vulnerabilities privately through GitHub security advisories for this repository where available, or contact the maintainer through https://github.com/Sharif899. Do not open a public issue containing exploit details, secrets or private data.

Include the affected endpoint or file, reproduction steps, expected behaviour, actual behaviour and impact. Redact every key and personal detail.

## Scope

Reports are especially welcome for authentication bypass, submitter key exposure, model key handling, server side request forgery, stored cross site scripting, quota bypass, blind review leakage and audit log tampering.

## Safe testing

Test only against your own local instance or data you own. Do not attack the live service, other users, model providers or shared infrastructure. Stop testing if private data becomes accessible and report what happened.

## Response

The maintainer will acknowledge a credible report, investigate, prepare a fix and credit the reporter with permission after users are protected. No bounty is promised.

## Account and webhook security

Verification, reset and invitation tokens are random, hashed at rest, expiring and single use. Password reset revokes sessions. Invitations bind to the invited email. Webhook destinations must be public HTTPS, redirects are refused, secrets are shown once and stored encrypted, payloads are HMAC signed and contain metadata only. Structured logs exclude query strings and secrets.
