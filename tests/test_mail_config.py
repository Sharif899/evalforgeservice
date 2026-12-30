"""Mail settings strip paste whitespace from operator dashboards.

A stray space or newline around a pasted Mailjet, Brevo or SMTP
credential otherwise becomes a provider 401 with a correct key.
Transport is stubbed; no real mail and no real keys.
"""
import base64
import json

from evalforgeservice.config import Settings
from evalforgeservice.services import mail


class FakeResponse:
    def __init__(self, status, payload=None):
        self.status = status
        self._payload = payload or {}

    def read(self, size=-1):
        return json.dumps(self._payload).encode()[:size]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_mailjet_whitespace_keys_and_sender_are_stripped(monkeypatch):
    settings = Settings(
        mailjet_api_key="  test-api-key\n",
        mailjet_secret_key="\ttest-secret-key ",
        mail_from="  sherifolabode@gmail.com\n",
        mail_from_name=" EvalForge ",
    )
    assert settings.mailjet_api_key == "test-api-key"
    assert settings.mailjet_secret_key == "test-secret-key"
    assert settings.mail_from_address() == "sherifolabode@gmail.com"
    assert settings.mail_provider() == "mailjet"

    seen = {}

    def fake_urlopen(request, timeout):
        seen["headers"] = dict(request.header_items())
        seen["body"] = json.loads(request.data.decode())
        return FakeResponse(200, {"Messages": [{
            "Status": "success",
            "To": [{"Email": "ada@example.com", "MessageID": 12345,
                    "MessageUUID": "message-uuid"}],
        }]})

    monkeypatch.setattr(mail.urllib.request, "urlopen", fake_urlopen)
    assert mail.send_email(settings, "ada@example.com",
                           "Verify", "body") is True
    expected = "Basic " + base64.b64encode(
        b"test-api-key:test-secret-key").decode()
    assert seen["headers"]["Authorization"] == expected
    sender = seen["body"]["Messages"][0]["From"]
    assert sender == {"Email": "sherifolabode@gmail.com",
                      "Name": "EvalForge"}


def test_brevo_whitespace_key_and_sender_are_stripped(monkeypatch):
    settings = Settings(
        mailjet_api_key="",
        mailjet_secret_key="",
        brevo_api_key="  test-key-not-real\n",
        mail_from="\tsherifolabode@gmail.com ",
        mail_from_name=" EvalForge\n",
    )
    assert settings.brevo_api_key == "test-key-not-real"
    assert settings.mail_provider() == "brevo"

    seen = {}

    def fake_urlopen(request, timeout):
        seen["headers"] = dict(request.header_items())
        seen["body"] = json.loads(request.data.decode())
        return FakeResponse(201)

    monkeypatch.setattr(mail.urllib.request, "urlopen", fake_urlopen)
    assert mail.send_email(settings, "ada@example.com",
                           "Verify", "body") is True
    assert seen["headers"]["Api-key"] == "test-key-not-real"
    assert seen["body"]["sender"] == {
        "name": "EvalForge", "email": "sherifolabode@gmail.com"}


def test_smtp_whitespace_values_are_stripped():
    settings = Settings(
        mailjet_api_key="",
        mailjet_secret_key="",
        brevo_api_key="",
        mail_from="",
        smtp_host=" smtp.example.com\n",
        smtp_username=" user@example.com ",
        smtp_password="\tapp-password ",
        smtp_from=" sender@example.com\n",
    )
    assert settings.smtp_host == "smtp.example.com"
    assert settings.smtp_username == "user@example.com"
    assert settings.smtp_password == "app-password"
    assert settings.mail_from_address() == "sender@example.com"
    assert settings.mail_provider() == "smtp"


def test_whitespace_only_mail_values_are_unconfigured():
    settings = Settings(
        mailjet_api_key="  ",
        mailjet_secret_key="\n",
        brevo_api_key=" \t",
        mail_from="  ",
        smtp_host=" ",
        smtp_from="\n",
    )
    assert settings.mail_provider() == "none"
    assert settings.mail_enabled() is False
