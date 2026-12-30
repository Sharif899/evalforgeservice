"""Brevo HTTPS mail route: payload, status handling, fallback choice.

The transport is stubbed at urlopen so no real mail is sent and no
real key exists in tests. Live delivery is proved separately by the
operator email proof, never by these tests.
"""
import json
import urllib.error

from evalforgeservice.config import Settings
from evalforgeservice.services import mail


def brevo_settings(**over):
    base = dict(brevo_api_key="test-key-not-real",
                mail_from="sherifolabode@gmail.com",
                mail_from_name="EvalForge",
                public_base_url="https://evalforgeservice.onrender.com")
    base.update(over)
    return Settings(**base)


class FakeResponse:
    def __init__(self, status):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_brevo_payload_sender_recipient_text():
    payload = mail.brevo_payload(brevo_settings(), "ada@example.com",
                                 "Verify", "link body")
    assert payload == {
        "sender": {"name": "EvalForge",
                   "email": "sherifolabode@gmail.com"},
        "to": [{"email": "ada@example.com"}],
        "subject": "Verify",
        "textContent": "link body",
    }


def test_brevo_sender_name_from_mail_from():
    settings = brevo_settings(mail_from="EvalForge <a@example.com>")
    payload = mail.brevo_payload(settings, "b@example.com", "s", "body")
    assert payload["sender"] == {"name": "EvalForge",
                                 "email": "a@example.com"}


def test_brevo_201_is_sent_and_key_header_only(monkeypatch):
    seen = {}

    def fake_urlopen(request, timeout):
        seen["url"] = request.full_url
        seen["headers"] = dict(request.header_items())
        seen["body"] = json.loads(request.data.decode())
        seen["timeout"] = timeout
        return FakeResponse(201)

    monkeypatch.setattr(mail.urllib.request, "urlopen", fake_urlopen)
    assert mail.send_email(brevo_settings(), "ada@example.com",
                           "Verify", "body") is True
    assert seen["url"] == "https://api.brevo.com/v3/smtp/email"
    assert seen["body"]["to"] == [{"email": "ada@example.com"}]
    assert "test-key-not-real" not in json.dumps(seen["body"])


def test_brevo_http_error_is_not_sent(monkeypatch):
    def fake_urlopen(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 401, "no",
                                     None, None)

    monkeypatch.setattr(mail.urllib.request, "urlopen", fake_urlopen)
    assert mail.send_email(brevo_settings(), "ada@example.com",
                           "Verify", "body") is False


def test_unconfigured_mail_is_honest_false():
    settings = Settings(brevo_api_key="", mail_from="", smtp_host="",
                        smtp_from="")
    assert settings.mail_enabled() is False
    assert settings.mail_provider() == "none"
    assert mail.send_email(settings, "ada@example.com", "s", "b") is False


def test_provider_preference_brevo_then_smtp():
    assert brevo_settings().mail_provider() == "brevo"
    smtp_only = Settings(brevo_api_key="", mail_from="a@example.com",
                         smtp_host="smtp.example.com", smtp_port=2525)
    assert smtp_only.mail_provider() == "smtp"
    assert smtp_only.mail_enabled() is True
