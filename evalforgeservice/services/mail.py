"""Transactional email through an operator configured provider.

Preferred route is the Mailjet HTTPS API, because Render free web
services block outbound SMTP ports 25, 465 and 587, so plain SMTP
times out in production even with correct credentials. Mailjet free
plan needs no card and no sending domain: one sender address
validated by an emailed link is enough, 200 emails a day. Brevo
HTTPS stays as second route. SMTP stays as a fallback for hosts
that allow it (use port 2525 where the provider offers it).

No provider is simulated. When nothing is configured, send_email
returns False and callers state delivery is not configured. API
keys, tokens and message bodies are never logged; only the provider
name and HTTP status are recorded.
"""
from __future__ import annotations

import base64
import json
import logging
import smtplib
import ssl
import urllib.error
import urllib.request
from email.message import EmailMessage
from email.utils import parseaddr

log = logging.getLogger("evalforge.mail")

BREVO_SEND_URL = "https://api.brevo.com/v3/smtp/email"
MAILJET_SEND_URL = "https://api.mailjet.com/v3.1/send"


def _sender_parts(raw_from, default_name):
    name, address = parseaddr(raw_from or "")
    return (name or default_name or "EvalForge"), address.strip()


def brevo_payload(settings, to, subject, body):
    name, address = _sender_parts(settings.mail_from_address(),
                                  settings.mail_from_name)
    return {
        "sender": {"name": name, "email": address},
        "to": [{"email": to}],
        "subject": subject,
        "textContent": body,
    }


def mailjet_payload(settings, to, subject, body):
    name, address = _sender_parts(settings.mail_from_address(),
                                  settings.mail_from_name)
    return {"Messages": [{
        "From": {"Email": address, "Name": name},
        "To": [{"Email": to}],
        "Subject": subject,
        "TextPart": body,
    }]}


def _send_mailjet(settings, to, subject, body):
    token = base64.b64encode(
        f"{settings.mailjet_api_key}:{settings.mailjet_secret_key}".encode()
    ).decode()
    request = urllib.request.Request(
        MAILJET_SEND_URL,
        data=json.dumps(mailjet_payload(settings, to, subject, body)).encode(),
        headers={
            "accept": "application/json",
            "authorization": f"Basic {token}",
            "content-type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            status = response.status
            payload = json.loads(response.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        status = exc.code
        payload = {}
    except Exception:
        log.exception("mail_failed", extra={"event": "mail_failed",
                                            "provider": "mailjet"})
        return False
    messages = payload.get("Messages") or []
    if status == 200 and messages and messages[0].get("Status") == "success":
        log.info("mail_sent", extra={"event": "mail_sent",
                                     "provider": "mailjet"})
        return True
    log.warning("mail_failed", extra={"event": "mail_failed",
                                      "provider": "mailjet",
                                      "status": status})
    return False


def _send_brevo(settings, to, subject, body):
    request = urllib.request.Request(
        BREVO_SEND_URL,
        data=json.dumps(brevo_payload(settings, to, subject, body)).encode(),
        headers={
            "accept": "application/json",
            "api-key": settings.brevo_api_key,
            "content-type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            status = response.status
    except urllib.error.HTTPError as exc:
        status = exc.code
    except Exception:
        log.exception("mail_failed", extra={"event": "mail_failed",
                                            "provider": "brevo"})
        return False
    if status in (201, 202):
        log.info("mail_sent", extra={"event": "mail_sent",
                                     "provider": "brevo"})
        return True
    log.warning("mail_failed", extra={"event": "mail_failed",
                                      "provider": "brevo",
                                      "status": status})
    return False


def _send_smtp(settings, to, subject, body):
    msg = EmailMessage()
    msg["From"] = settings.mail_from_address()
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port,
                          timeout=15) as smtp:
            if settings.smtp_starttls:
                smtp.starttls(context=ssl.create_default_context())
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(msg)
        log.info("mail_sent", extra={"event": "mail_sent",
                                     "provider": "smtp"})
        return True
    except Exception:
        log.exception("mail_failed", extra={"event": "mail_failed",
                                            "provider": "smtp"})
        return False


def send_email(settings, to, subject, body):
    if (settings.mailjet_api_key and settings.mailjet_secret_key
            and settings.mail_from_address()):
        return _send_mailjet(settings, to, subject, body)
    if settings.brevo_api_key and settings.mail_from_address():
        return _send_brevo(settings, to, subject, body)
    if settings.smtp_host and settings.mail_from_address():
        return _send_smtp(settings, to, subject, body)
    log.warning("mail_not_configured",
                extra={"event": "mail_not_configured"})
    return False
