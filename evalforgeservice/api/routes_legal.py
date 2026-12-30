"""Public legal, contact and pricing pages.

These pages describe the service as it actually operates today.
Billing is not enabled on this deployment, so the pricing and refund
pages say so plainly instead of presenting a checkout that does not
exist. When a payment provider is approved and connected, update
these pages in the same change that enables checkout.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(tags=["legal"])

CONTACT_EMAIL = "sherifolabode@gmail.com"
OPERATOR = "Sherif Olabode, trading as EvalForge"
ADDRESS = "18 Allen Avenue, Ikeja, Lagos 100001, Nigeria"
UPDATED = "30 December 2026"

_NAV = (
    '<nav aria-label="EvalForge pages"><p>'
    '<a href="/">Home</a> | <a href="/dashboard">Dashboard</a> | '
    '<a href="/plans">Pricing</a> | <a href="/terms">Terms</a> | '
    '<a href="/privacy">Privacy</a> | <a href="/refund">Refunds</a> | '
    '<a href="/contact">Contact</a> | <a href="/docs">API docs</a>'
    "</p></nav>"
)


def _page(title: str, body: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} | EvalForge</title>
<style>
body {{ font-family: system-ui, sans-serif; background: #FAF9F6; color: #16211A; margin: 2em auto; max-width: 820px; padding: 0 1em; line-height: 1.55; }}
h1, h2 {{ color: #1A6B45; }} a {{ color: #1A6B45; }}
:focus-visible {{ outline: 3px solid #1A6B45; outline-offset: 2px; }}
.card {{ background: #fff; border: 1px solid #E3E8E3; border-radius: 12px; padding: 1em 1.2em; margin: 1em 0; }}
</style></head><body>
<main>
{_NAV}
<h1>{title}</h1>
<p>Last updated {UPDATED}. Operator: {OPERATOR}.</p>
{body}
{_NAV}
</main>
</body></html>"""


@router.get("/terms", response_class=HTMLResponse)
def terms():
    return _page("Terms of Service", f"""
<h2>What EvalForge is</h2>
<p>EvalForge is an AI evaluation, benchmarking, red teaming and judge
calibration service operated by {OPERATOR}. By creating an account,
using an API key or submitting an evaluation run, you agree to these
terms.</p>
<h2>Accounts and API keys</h2>
<p>You are responsible for activity under your account and API keys.
Keep keys secret, revoke a key immediately if it leaks, and do not
share an account to evade usage caps. Organisation owners and admins
are responsible for the members they invite and the roles they grant.</p>
<h2>Your content and model keys</h2>
<p>Models under test are bring your own key. You confirm you have the
right to use any model key, prompt, dataset or other material you
submit. Do not submit sensitive personal data, secrets or regulated
data through free tier model or judge providers. Provider keys you
submit for a run are encrypted for the run and wiped on normal
terminal paths; do not reuse a high value production key for
evaluation runs.</p>
<h2>Acceptable use</h2>
<p>Do not use EvalForge to break the law, attack third party systems,
evade provider safety controls for harmful ends, scrape or overload
the service, probe other tenants' data, or misrepresent evaluation
results. Red teaming your own models, or models you are authorised to
test, is the intended use.</p>
<h2>Results and their limits</h2>
<p>Scores combine deterministic rubric checks and an LLM judge. They
are screening and release gate evidence, not a certification, safety
guarantee or legal compliance opinion. The public leaderboard is
unverified screening evidence: submitters choose models and endpoints,
so rankings are not certified benchmark claims. Yoruba and Nigerian
Pidgin suites require fluent speaker validation before being treated
as verified benchmarks. You remain responsible for deployment
decisions about your models.</p>
<h2>Private and public runs</h2>
<p>New runs are private by default. A run you mark public may appear
on public leaderboards and public report links. Do not mark a run
public if it contains material you cannot publish.</p>
<h2>Availability and changes</h2>
<p>The service is provided as available, within daily caps and rate
limits. Features, suites, caps and these terms may change; material
changes will be reflected on this page with a new date. Paid pilots
and enterprise licences, when offered, are governed by the written
agreement for that engagement together with these terms.</p>
<h2>Liability</h2>
<p>To the extent permitted by law, EvalForge is not liable for
indirect or consequential loss arising from use of the service or
reliance on evaluation results. Nothing in these terms limits
liability that cannot lawfully be limited.</p>
<h2>Contact</h2>
<p>Questions about these terms: <a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a>,
{ADDRESS}.</p>
""")


@router.get("/privacy", response_class=HTMLResponse)
def privacy():
    return _page("Privacy Policy", f"""
<h2>Data we hold</h2>
<p>Account data: your name, email address, hashed password, hashed
session tokens, organisation memberships and roles. Service data:
API key prefixes and hashes (never the full key after creation),
evaluation runs, model answers, scores, judge reasons, blind review
grades, usage metering, webhook destinations and delivery records,
and audit events for account, organisation and key actions. Operational
logs record request method, path, status and duration, without query
strings or secrets.</p>
<h2>Model and judge providers</h2>
<p>Evaluation prompts and model answers are sent to the model provider
you choose with your own key, and to the judge provider configured by
the operator, for scoring. Do not submit sensitive personal data,
secrets or regulated data, especially through free tier providers.
Their handling is governed by their own terms.</p>
<h2>What we do not do</h2>
<p>We do not sell personal data. We do not use your private runs to
train models. Private runs are readable only by their owner, their
organisation members with access, and the operator admin. Runs you
mark public, and public leaderboard entries, are visible to anyone.</p>
<h2>Email</h2>
<p>We send account email such as verification, password reset and
organisation invitations when mail transport is configured. We do not
send marketing email without consent.</p>
<h2>Retention and your rights</h2>
<p>Account and run data is kept while your account is active so your
history, reports and calibration records remain available. You may
request access, correction, export or deletion of your personal data
by emailing <a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a>. Deleting
an account removes access to its private runs and reports, subject to
records we must keep for security, abuse prevention or legal reasons.</p>
<h2>Security</h2>
<p>Passwords and tokens are hashed, API keys are shown once and stored
hashed, provider keys for runs are encrypted, and access is scoped by
account, organisation role and run visibility. No system is perfectly
secure; report a suspected issue to the contact email.</p>
<h2>Contact</h2>
<p>{OPERATOR}, {ADDRESS}. Email
<a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a>.</p>
""")


@router.get("/refund", response_class=HTMLResponse)
def refund():
    return _page("Refund Policy", f"""
<h2>Current billing status</h2>
<p>No checkout is enabled on this deployment today and nothing on this
site charges a card. Community use is free within daily caps. Paid
pilots and enterprise licences are arranged directly with the
operator under a written agreement, so this policy states how refunds
work for those engagements and for subscriptions once a payment
provider is approved and connected.</p>
<h2>Paid pilots and enterprise engagements</h2>
<p>If EvalForge cannot deliver the agreed pilot or licence scope, you
may cancel the undelivered part and receive a refund of fees paid for
work not yet performed. Work already performed, reports already
delivered and third party costs already incurred with your approval
are not refundable. Raise a problem promptly by email so it can be
fixed or refunded fairly.</p>
<h2>Subscriptions, once enabled</h2>
<p>When self serve subscriptions launch through an approved payment
provider, you may cancel at any time to stop future renewals. If a
renewal was charged in error, or the paid service was unavailable for
a material part of the paid period and we cannot restore it, contact
us within 14 days of the charge for a refund of that charge. Usage
already consumed and periods already used are not refundable except
where consumer law requires otherwise. Approved refunds are returned
to the original payment method through the payment provider.</p>
<h2>How to request a refund</h2>
<p>Email <a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a> with the
account email, engagement or invoice reference, charge date and the
reason. We reply with the decision and, where approved, the provider
refund reference.</p>
""")


@router.get("/contact", response_class=HTMLResponse)
def contact():
    return _page("Contact", f"""
<div class="card">
<h2>EvalForge</h2>
<p>{OPERATOR}<br>{ADDRESS}</p>
<p>Email: <a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a></p>
</div>
<p>Use this email for paid pilots, enterprise licences, private
deployments, billing and refund questions, privacy requests, security
reports and support. Include your account email and, for a run or
invoice question, the run or invoice reference. Never email passwords,
API keys, provider keys or card details.</p>
<p>Product links: <a href="/plans">Pricing</a>,
<a href="/dashboard">Dashboard</a>, <a href="/docs">API docs</a>,
<a href="/">Leaderboard</a>.</p>
""")


@router.get("/plans", response_class=HTMLResponse)
def plans():
    return _page("Pricing", f"""
<p>Machine readable pricing is at <a href="/pricing">/pricing</a>.
No checkout is enabled on this deployment today: nothing here charges
a card. Paid plans start only after a payment provider is approved,
payout is confirmed, and checkout is connected and tested.</p>
<div class="card"><h2>Community</h2>
<p><strong>Free.</strong> Private bring your own key runs within daily
caps, public leaderboard opt in, JSON and branded Unicode PDF
reports, email verification and invitations, signed webhooks.</p></div>
<div class="card"><h2>Pilot</h2>
<p><strong>Quoted per engagement.</strong> Up to 200 reviewed cases,
blind human calibration, release gate report, priority fixes list and
webhook delivery records. Arrange by email:
<a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a>.</p></div>
<div class="card"><h2>Enterprise</h2>
<p><strong>Quoted per licence.</strong> Private deployment, custom
suites, support and integration, audit exports and backup restore
drill. Arrange by email:
<a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a>.</p></div>
<p>See <a href="/terms">Terms</a>, <a href="/privacy">Privacy</a> and
<a href="/refund">Refund Policy</a> before buying.</p>
""")
