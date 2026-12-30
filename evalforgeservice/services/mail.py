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
keys, tokens, recipients and message bodies are never logged. Mailjet
success requires a per message success status plus a real message
identifier, so a sandbox style success with no identifier is reported
as failure instead of silently pretending mail was queued. Safe
provider error codes and redacted error text are logged for diagnosis.
"""
from __future__ import annotations

import base64
import json
import logging
import re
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


def _reply_to_parts(settings):
    """Optional Reply-To identity, or None when unset or malformed.

    MAIL_REPLY_TO accepts a bare address or "Name <address>". A
    malformed value is omitted rather than breaking delivery of
    verification and reset mail. This lets a future authenticated
    sending subdomain (which has no inbox) route human replies to
    a real mailbox.
    """
    raw = getattr(settings, "mail_reply_to", "") or ""
    name, address = parseaddr(raw.strip())
    address = address.strip()
    if not address or "@" not in address or " " in address:
        return None
    return name.strip(), address


def brevo_payload(settings, to, subject, body):
    name, address = _sender_parts(settings.mail_from_address(),
                                  settings.mail_from_name)
    payload = {
        "sender": {"name": name, "email": address},
        "to": [{"email": to}],
        "subject": subject,
        "textContent": body,
    }
    reply_to = _reply_to_parts(settings)
    if reply_to:
        reply_name, reply_address = reply_to
        payload["replyTo"] = {"email": reply_address}
        if reply_name:
            payload["replyTo"]["name"] = reply_name
    return payload


def mailjet_payload(settings, to, subject, body):
    name, address = _sender_parts(settings.mail_from_address(),
                                  settings.mail_from_name)
    message = {
        "From": {"Email": address, "Name": name},
        "To": [{"Email": to}],
        "Subject": subject,
        "TextPart": body,
    }
    reply_to = _reply_to_parts(settings)
    if reply_to:
        reply_name, reply_address = reply_to
        message["ReplyTo"] = {"Email": reply_address}
        if reply_name:
            message["ReplyTo"]["Name"] = reply_name
    return {
        "SandboxMode": False,
        "AdvanceErrorHandling": True,
        "Messages": [message],
    }


def _safe_mailjet_error_text(value):
    text = str(value or "")[:300]
    return re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
                  "[email]", text)


def _mailjet_error_fields(payload, message):
    errors = []
    if isinstance(message, dict):
        errors.extend(message.get("Errors") or [])
    if isinstance(payload, dict) and payload.get("ErrorCode"):
        errors.append(payload)
    fields = {}
    for error in errors:
        if not isinstance(error, dict):
            continue
        if error.get("ErrorCode") and "mail_error_code" not in fields:
            fields["mail_error_code"] = str(error["ErrorCode"])[:80]
        if error.get("ErrorMessage") and "mail_error_message" not in fields:
            fields["mail_error_message"] = _safe_mailjet_error_text(
                error["ErrorMessage"])
        related = error.get("ErrorRelatedTo")
        if related and "mail_error_related" not in fields:
            if isinstance(related, list):
                related = ",".join(str(item) for item in related)
            fields["mail_error_related"] = _safe_mailjet_error_text(related)[:160]
        if len(fields) == 3:
            break
    return fields


def _mailjet_recipient_ids(message):
    ids = {}
    recipients = message.get("To") if isinstance(message, dict) else None
    if not isinstance(recipients, list):
        return ids
    for recipient in recipients:
        if not isinstance(recipient, dict):
            continue
        message_id = str(recipient.get("MessageID") or "").strip()
        message_uuid = str(recipient.get("MessageUUID") or "").strip()
        if message_id and message_id != "0":
            ids["message_id"] = message_id[:80]
        if message_uuid:
            ids["message_uuid"] = message_uuid[:80]
        if ids:
            break
    return ids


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
            payload = json.loads(response.read(65536).decode() or "{}")
    except urllib.error.HTTPError as exc:
        status = exc.code
        try:
            payload = json.loads(exc.read(65536).decode() or "{}")
        except Exception:
            payload = {}
    except Exception:
        log.exception("mail_failed", extra={"event": "mail_failed",
                                            "provider": "mailjet"})
        return False
    if not isinstance(payload, dict):
        payload = {}
    messages = payload.get("Messages")
    message = messages[0] if isinstance(messages, list) and messages else {}
    if not isinstance(message, dict):
        message = {}
    mailjet_status = str(message.get("Status") or "")[:40]
    recipient_ids = _mailjet_recipient_ids(message)
    if status == 200 and mailjet_status == "success" and recipient_ids:
        log.info("mail_sent", extra={"event": "mail_sent",
                                     "provider": "mailjet",
                                     "status": status,
                                     "mailjet_status": mailjet_status,
                                     **recipient_ids})
        return True
    extra = {"event": "mail_failed", "provider": "mailjet",
             "status": status, "mailjet_status": mailjet_status,
             **_mailjet_error_fields(payload, message)}
    if status == 200 and mailjet_status == "success" and not recipient_ids:
        extra["mail_error_code"] = "missing_message_id"
        extra["mail_error_message"] = (
            "Mailjet reported success without a message identifier; "
            "treating it as not queued")
    log.warning("mail_failed", extra=extra)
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
    reply_to = _reply_to_parts(settings)
    if reply_to:
        reply_name, reply_address = reply_to
        msg["Reply-To"] = (
            f"{reply_name} <{reply_address}>" if reply_name
            else reply_address)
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
