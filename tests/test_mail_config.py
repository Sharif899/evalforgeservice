"""Mail settings and emailed account link origin.

Mail settings strip paste whitespace from operator dashboards.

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


def test_public_base_url_uses_render_external_url_when_unset(monkeypatch):
    monkeypatch.delenv("PUBLIC_BASE_URL", raising=False)
    monkeypatch.setenv(
        "RENDER_EXTERNAL_URL", "https://evalforgeservice.onrender.com/")
    assert Settings().public_base_url == (
        "https://evalforgeservice.onrender.com")


def test_public_base_url_explicit_value_wins_over_render(monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE_URL", " https://example.com/\n")
    monkeypatch.setenv(
        "RENDER_EXTERNAL_URL", "https://evalforgeservice.onrender.com")
    assert Settings().public_base_url == "https://example.com"


def test_public_base_url_localhost_never_emailed_from_render(monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE_URL", "http://localhost:8000")
    monkeypatch.setenv(
        "RENDER_EXTERNAL_URL", "https://evalforgeservice.onrender.com")
    assert Settings().public_base_url == (
        "https://evalforgeservice.onrender.com")


def test_public_base_url_local_default_without_hosting(monkeypatch):
    monkeypatch.delenv("PUBLIC_BASE_URL", raising=False)
    monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)
    assert Settings().public_base_url == "http://localhost:8000"
    assert Settings(
        public_base_url=" https://example.com/ ").public_base_url == (
            "https://example.com")


def test_fresh_register_verify_link_dashboard_route(client, monkeypatch):
    """Fresh account link is a loadable dashboard URL, then verifies."""
    from evalforgeservice.api import routes_accounts
    sent = []
    monkeypatch.setattr(
        routes_accounts, "send_email",
        lambda settings, to, subject, body: sent.append(body) or True)
    # The test app settings carry the production style origin through
    # the same field the email builder reads.
    client.app.state.app_state.settings.public_base_url = (
        "https://evalforgeservice.onrender.com")
    reply = client.post("/auth/register", json={
        "email": "verifylink@example.com",
        "password": "correct horse battery",
        "display_name": "Verify Link", "org_name": "Verify Link Labs"})
    assert reply.status_code == 201, reply.text
    assert reply.json()["email_verification_sent"] is True
    body = sent[-1]
    assert "https://evalforgeservice.onrender.com/dashboard?verify_token=" in body
    assert "localhost" not in body
    token = body.split("verify_token=")[1].split()[0]
    page = client.get(f"/dashboard?verify_token={token}")
    assert page.status_code == 200
    assert "verify_token" in page.text
    assert "/auth/verify-email" in page.text
    verified = client.post("/auth/verify-email", json={"token": token})
    assert verified.status_code == 200, verified.text
    assert verified.json()["user"]["email_verified"] is True
    assert client.post(
        "/auth/verify-email", json={"token": token}).status_code == 400


def test_mailjet_reply_to_is_included_and_stripped():
    settings = Settings(
        mailjet_api_key="test-api-key", mailjet_secret_key="test-secret",
        mail_from="support@evalforge.example.com",
        mail_reply_to="  Sherif Olabode <sherifolabode@gmail.com>\n",
    )
    assert settings.mail_reply_to == (
        "Sherif Olabode <sherifolabode@gmail.com>")
    message = mail.mailjet_payload(
        settings, "ada@example.com", "Verify", "body")["Messages"][0]
    assert message["ReplyTo"] == {
        "Email": "sherifolabode@gmail.com", "Name": "Sherif Olabode"}


def test_brevo_reply_to_bare_address():
    settings = Settings(
        brevo_api_key="test-key", mail_from="support@example.com",
        mail_reply_to=" sherifolabode@gmail.com ",
    )
    payload = mail.brevo_payload(
        settings, "ada@example.com", "Verify", "body")
    assert payload["replyTo"] == {"email": "sherifolabode@gmail.com"}


def test_smtp_reply_to_header(monkeypatch):
    settings = Settings(
        mailjet_api_key="", mailjet_secret_key="", brevo_api_key="",
        mail_from="support@example.com", smtp_host="smtp.example.com",
        smtp_starttls=False,
        mail_reply_to="Sherif Olabode <sherifolabode@gmail.com>",
    )
    sent = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def send_message(self, msg):
            sent["msg"] = msg

    monkeypatch.setattr(mail.smtplib, "SMTP", FakeSMTP)
    assert mail.send_email(
        settings, "ada@example.com", "Verify", "body") is True
    assert sent["msg"]["Reply-To"] == (
        "Sherif Olabode <sherifolabode@gmail.com>")


def test_reply_to_unset_or_malformed_is_omitted():
    for value in ("", "  ", "not-an-address", "Name <missing-at>"):
        settings = Settings(
            mail_from="support@example.com", mail_reply_to=value)
        message = mail.mailjet_payload(
            settings, "ada@example.com", "Verify", "body")["Messages"][0]
        assert "ReplyTo" not in message
        payload = mail.brevo_payload(
            settings, "ada@example.com", "Verify", "body")
        assert "replyTo" not in payload
