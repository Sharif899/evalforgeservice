"""Duplicate auth and invitation email guards.

On 30 December 2026 repeated operator retries sent viewer
invitations at 20:23, 20:24 and 20:25 WAT, each revoking the
previous link, because the dashboard showed no pending invitation
and the API had no duplicate guard. Reset requests likewise sent a
fresh email and invalidated the previous link on every click.
"""
from evalforgeservice.api import routes_accounts


def _capture_mail(monkeypatch, result=True):
    sent = []

    def fake(settings, to, subject, body):
        sent.append((to, subject))
        return result

    monkeypatch.setattr(routes_accounts, "send_email", fake)
    return sent


def _register(client, email="dup@example.com"):
    reply = client.post("/auth/register", json={
        "email": email, "password": "correct horse battery",
        "display_name": "Dup", "org_name": "Dup Labs"})
    assert reply.status_code == 201, reply.text
    return reply.json()


def test_repeated_reset_clicks_send_one_email(client, monkeypatch):
    sent = _capture_mail(monkeypatch)
    _register(client)
    sent.clear()
    replies = [client.post("/auth/password-reset/request",
                           json={"email": "dup@example.com"})
               for _ in range(3)]
    assert [r.status_code for r in replies] == [200, 200, 200]
    assert replies[0].json() == replies[1].json() == replies[2].json()
    assert [s for _, s in sent if "Reset" in s] == [
        "Reset your EvalForge password"]


def test_failed_reset_delivery_can_retry_at_once(client, monkeypatch):
    sent = _capture_mail(monkeypatch, result=False)
    _register(client)
    sent.clear()
    for _ in range(2):
        assert client.post(
            "/auth/password-reset/request",
            json={"email": "dup@example.com"}).status_code == 200
    # No cooldown is recorded for a failed send, so both attempts
    # reached the mail route instead of being silently suppressed.
    assert len([s for _, s in sent if "Reset" in s]) == 2


def test_repeated_resend_verification_sends_one_email(client, monkeypatch):
    sent = _capture_mail(monkeypatch)
    _register(client)
    sent.clear()
    for _ in range(3):
        reply = client.post("/auth/resend-verification",
                            json={"email": "dup@example.com"})
        assert reply.status_code == 200
    assert [s for _, s in sent if "Verify" in s] == [
        "Verify your EvalForge email"]


def test_duplicate_pending_invitation_blocked_without_email(
        client, monkeypatch):
    sent = _capture_mail(monkeypatch)
    owner = _register(client)
    org_id = owner["organization"]["id"]
    sent.clear()
    first = client.post(f"/orgs/{org_id}/invites", json={
        "email": "viewer@example.com", "role": "viewer"})
    assert first.status_code == 201, first.text
    second = client.post(f"/orgs/{org_id}/invites", json={
        "email": "viewer@example.com", "role": "viewer"})
    assert second.status_code == 409
    assert "already pending" in second.json()["detail"]
    assert len([s for _, s in sent if "Invitation" in s]) == 1
    # The first invitation is still the live pending one.
    invites = client.get(f"/orgs/{org_id}/invites").json()["invites"]
    pending = [i for i in invites if i["status"] == "pending"]
    assert [i["id"] for i in pending] == [first.json()["id"]]
    # Revoking it is the explicit route to a fresh invitation.
    assert client.delete(
        f"/orgs/{org_id}/invites/{first.json()['id']}"
    ).status_code == 200
    third = client.post(f"/orgs/{org_id}/invites", json={
        "email": "viewer@example.com", "role": "viewer"})
    assert third.status_code == 201, third.text
    assert len([s for _, s in sent if "Invitation" in s]) == 2


def test_dashboard_shows_pending_invites_and_disables_buttons(client):
    page = client.get("/dashboard").text
    assert "invitation pending" in page
    assert "revokeInvite" in page
    assert "if(b.disabled)return;b.disabled=true" in page
    assert 'id="forgotbtn"' in page and 'id="resendbtn"' in page
