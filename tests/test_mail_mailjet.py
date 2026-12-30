"""Mailjet HTTPS mail route: payload, status handling, preference.

Transport stubbed at urlopen; no real mail, no real keys. Live
delivery is proved separately by the operator email proof.
"""
import base64
import io
import logging
import json
import urllib.error

from evalforgeservice.config import Settings
from evalforgeservice.observability import JsonFormatter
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

    def read(self, size=-1):
        return json.dumps(self._payload).encode()[:size]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_mailjet_payload_sender_recipient_text():
    payload = mail.mailjet_payload(mailjet_settings(), "ada@example.com",
                                   "Verify", "link body")
    assert payload == {
        "SandboxMode": False,
        "AdvanceErrorHandling": True,
        "Messages": [{
            "From": {"Email": "sherifolabode@gmail.com", "Name": "EvalForge"},
            "To": [{"Email": "ada@example.com"}],
            "Subject": "Verify",
            "TextPart": "link body",
        }],
    }


def test_mailjet_success_status_is_sent_keys_header_only(monkeypatch):
    seen = {}

    def fake_urlopen(request, timeout):
        seen["url"] = request.full_url
        seen["headers"] = dict(request.header_items())
        seen["body"] = json.loads(request.data.decode())
        return FakeResponse(200, {"Messages": [{
            "Status": "success",
            "To": [{"Email": "ada@example.com", "MessageID": 12345,
                    "MessageUUID": "message-uuid"}],
        }]})

    monkeypatch.setattr(mail.urllib.request, "urlopen", fake_urlopen)
    assert mail.send_email(mailjet_settings(), "ada@example.com",
                           "Verify", "body") is True
    assert seen["url"] == "https://api.mailjet.com/v3.1/send"
    expected = "Basic " + base64.b64encode(
        b"test-api-key:test-secret-key").decode()
    assert seen["headers"]["Authorization"] == expected
    assert "test-secret-key" not in json.dumps(seen["body"])


def test_mailjet_error_status_in_200_is_not_sent_and_logged(monkeypatch, caplog):
    def fake_urlopen(request, timeout):
        return FakeResponse(200, {"Messages": [{
            "Status": "error",
            "Errors": [{
                "ErrorCode": "mj-0013",
                "ErrorMessage": "Sender sherifolabode@gmail.com is not authorized",
                "ErrorRelatedTo": ["From"],
            }],
        }]})

    monkeypatch.setattr(mail.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(mail.log, "propagate", True)
    monkeypatch.setattr(logging.getLogger("evalforge"), "propagate", True)
    with caplog.at_level(logging.WARNING, logger="evalforge.mail"):
        assert mail.send_email(mailjet_settings(), "ada@example.com",
                               "Verify", "body") is False
    record = caplog.records[-1]
    assert record.provider == "mailjet"
    assert record.status == 200
    assert record.mailjet_status == "error"
    assert record.mail_error_code == "mj-0013"
    assert record.mail_error_related == "From"
    formatted = JsonFormatter().format(record)
    assert "mj-0013" in formatted
    assert "sherifolabode@gmail.com" not in formatted
    assert "[email]" in formatted


def test_mailjet_success_without_message_id_is_not_sent(monkeypatch, caplog):
    def fake_urlopen(request, timeout):
        return FakeResponse(200, {"Messages": [{
            "Status": "success",
            "To": [{"Email": "ada@example.com", "MessageID": 0,
                    "MessageUUID": ""}],
        }]})

    monkeypatch.setattr(mail.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(mail.log, "propagate", True)
    monkeypatch.setattr(logging.getLogger("evalforge"), "propagate", True)
    with caplog.at_level(logging.WARNING, logger="evalforge.mail"):
        assert mail.send_email(mailjet_settings(), "ada@example.com",
                               "Verify", "body") is False
    assert caplog.records[-1].mail_error_code == "missing_message_id"


def test_mailjet_http_error_is_not_sent_and_body_logged(monkeypatch, caplog):
    def fake_urlopen(request, timeout):
        body = io.BytesIO(json.dumps({
            "ErrorCode": "mj-0001",
            "ErrorMessage": "Account is not activated",
            "ErrorRelatedTo": ["Account"],
        }).encode())
        raise urllib.error.HTTPError(request.full_url, 403, "no",
                                     None, body)

    monkeypatch.setattr(mail.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(mail.log, "propagate", True)
    monkeypatch.setattr(logging.getLogger("evalforge"), "propagate", True)
    with caplog.at_level(logging.WARNING, logger="evalforge.mail"):
        assert mail.send_email(mailjet_settings(), "ada@example.com",
                               "Verify", "body") is False
    record = caplog.records[-1]
    assert record.status == 403
    assert record.mail_error_code == "mj-0001"
    assert record.mail_error_message == "Account is not activated"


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
