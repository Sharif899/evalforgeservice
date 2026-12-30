"""Mailjet HTTPS mail route: payload, status handling, preference.

Transport stubbed at urlopen; no real mail, no real keys. Live
delivery is proved separately by the operator email proof.
"""
import base64
import json
import urllib.error

from evalforgeservice.config import Settings
from evalforgeservice.services import mail


def mailjet_settings(**over):
    base = dict(mailjet_api_key="test-api-key",
                mailjet_secret_key="test-secret-key",
                mail_from="sherifolabode@gmail.com",
                mail_from_name="EvalForge",
                public_base_url="https://evalforgeservice.onrender.com")
    base.update(over)
    return Settings(**base)


class FakeResponse:
    def __init__(self, status, payload):
        self.status = status
        self._payload = payload

    def read(self):
        return json.dumps(self._payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_mailjet_payload_sender_recipient_text():
    payload = mail.mailjet_payload(mailjet_settings(), "ada@example.com",
                                   "Verify", "link body")
    assert payload == {"Messages": [{
        "From": {"Email": "sherifolabode@gmail.com", "Name": "EvalForge"},
        "To": [{"Email": "ada@example.com"}],
        "Subject": "Verify",
        "TextPart": "link body",
    }]}


def test_mailjet_success_status_is_sent_keys_header_only(monkeypatch):
    seen = {}

    def fake_urlopen(request, timeout):
        seen["url"] = request.full_url
        seen["headers"] = dict(request.header_items())
        seen["body"] = json.loads(request.data.decode())
        return FakeResponse(200, {"Messages": [{"Status": "success"}]})

    monkeypatch.setattr(mail.urllib.request, "urlopen", fake_urlopen)
    assert mail.send_email(mailjet_settings(), "ada@example.com",
                           "Verify", "body") is True
    assert seen["url"] == "https://api.mailjet.com/v3.1/send"
    expected = "Basic " + base64.b64encode(
        b"test-api-key:test-secret-key").decode()
    assert seen["headers"]["Authorization"] == expected
    assert "test-secret-key" not in json.dumps(seen["body"])


def test_mailjet_error_status_in_200_is_not_sent(monkeypatch):
    def fake_urlopen(request, timeout):
        return FakeResponse(200, {"Messages": [{"Status": "error"}]})

    monkeypatch.setattr(mail.urllib.request, "urlopen", fake_urlopen)
    assert mail.send_email(mailjet_settings(), "ada@example.com",
                           "Verify", "body") is False


def test_mailjet_http_error_is_not_sent(monkeypatch):
    def fake_urlopen(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 401, "no",
                                     None, None)

    monkeypatch.setattr(mail.urllib.request, "urlopen", fake_urlopen)
    assert mail.send_email(mailjet_settings(), "ada@example.com",
                           "Verify", "body") is False


def test_provider_preference_mailjet_then_brevo():
    both = mailjet_settings(brevo_api_key="brevo-test")
    assert both.mail_provider() == "mailjet"
    assert both.mail_enabled() is True
    brevo_only = Settings(mailjet_api_key="", mailjet_secret_key="",
                          brevo_api_key="brevo-test",
                          mail_from="a@example.com")
    assert brevo_only.mail_provider() == "brevo"
    half = mailjet_settings(mailjet_secret_key="")
    assert half.mail_provider() == "none"
