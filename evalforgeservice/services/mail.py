"""Transactional email through operator configured SMTP.

No provider is simulated. When SMTP is not configured, send_email
returns False and callers state delivery is not configured. Tokens
are never logged.
"""
from __future__ import annotations
import logging, smtplib, ssl
from email.message import EmailMessage
log=logging.getLogger("evalforge.mail")

def send_email(settings,to:str,subject:str,body:str)->bool:
    if not settings.mail_enabled():
        log.warning("mail_not_configured",extra={"event":"mail_not_configured"})
        return False
    msg=EmailMessage(); msg["From"]=settings.smtp_from; msg["To"]=to; msg["Subject"]=subject; msg.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host,settings.smtp_port,timeout=15) as smtp:
            if settings.smtp_starttls: smtp.starttls(context=ssl.create_default_context())
            if settings.smtp_username: smtp.login(settings.smtp_username,settings.smtp_password)
            smtp.send_message(msg)
        log.info("mail_sent",extra={"event":"mail_sent"})
        return True
    except Exception:
        log.exception("mail_failed",extra={"event":"mail_failed"})
        return False
