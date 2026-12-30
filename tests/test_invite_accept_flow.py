"""Viewer invitation acceptance across registration and sign in.

Regression: Bilal opened his viewer invitation, registered, and
landed in his own Bilal owner workspace with the invited EvalForge
organisation absent. The dashboard tried to accept once on page
load, before he had an account or session, then stripped the token
from the URL, so acceptance could never be retried.

The token is now preserved in an httpOnly cookie and acceptance is
retried after registration, email verification and sign in. No real
email is sent in these tests.
"""
import secrets

import pytest

from evalforgeservice.api import routes_accounts
from evalforgeservice.dbmodels import OrganizationInvite, User
from evalforgeservice.security import hash_api_key


@pytest.fixture(autouse=True)
def no_email(monkeypatch):
    sent = []
    monkeypatch.setattr(
        routes_accounts, "send_email",
        lambda *a, **k: sent.append(a) or True)
    return sent


def _register(client, email, org):
    reply = client.post("/auth/register", json={
        "email": email, "password": "correct horse battery",
        "display_name": email.split("@")[0], "org_name": org})
    assert reply.status_code == 201, reply.text
    return reply.json()


def _invite_token(client, org_id, email, role="viewer"):
    reply = client.post(f"/orgs/{org_id}/invites",
                        json={"email": email, "role": role})
    assert reply.status_code == 201, reply.text
    plain = secrets.token_urlsafe(32)
    state = client.app.state.app_state
    with state.database.session() as session:
        row = (session.query(OrganizationInvite)
               .filter_by(org_id=org_id, email=email).one())
        row.token_hash = hash_api_key(plain)
        session.commit()
    return plain


def test_new_unverified_invitee_accepts_after_register(client):
    owner = _register(client, "ada@example.com", "Ada Labs")
    org_id = owner["organization"]["id"]
    token = _invite_token(client, org_id, "bilal@example.com")
    client.post("/auth/logout")

    page = client.get(f"/dashboard?invite_token={token}")
    assert page.status_code == 200
    cookie = page.headers["set-cookie"]
    assert "evalforge_pending_invite=" in cookie
    assert "HttpOnly" in cookie
    assert "pendingInvite=true" in page.text
    # Token is never handed to page script storage.
    assert "sessionStorage" not in page.text.split("pendingInvite")[1][:200]

    # Signed out acceptance fails but keeps the preserved invitation.
    assert client.post("/invites/accept", json={}).status_code == 401
    assert client.cookies.get("evalforge_pending_invite") == token

    # Registering creates his own owner workspace, email unverified,
    # exactly the state Bilal was stuck in.
    _register(client, "bilal@example.com", "Bilal")
    summary = client.get("/dashboard/summary").json()
    assert [o["name"] for o in summary["organizations"]] == ["Bilal"]
    assert summary["user"]["email_verified"] is False

    # The dashboard retry after registration accepts via the cookie.
    accepted = client.post("/invites/accept", json={})
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["organization"]["id"] == org_id
    assert accepted.json()["role"] == "viewer"
    assert not client.cookies.get("evalforge_pending_invite")

    summary = client.get("/dashboard/summary").json()
    roles = {o["name"]: o["role"] for o in summary["organizations"]}
    assert roles == {"Bilal": "owner", "Ada Labs": "viewer"}
    assert summary["user"]["email_verified"] is True
    # Viewer still cannot submit in the invited organisation.
    reply = client.post(
        "/runs",
        json={"model": "gemini-3.5-flash-lite", "provider": "gemini",
              "model_api_key": "testkey123", "task_ids": ["REA-F1"],
              "judge": False},
        headers={"X-EvalForge-Org-Id": str(org_id)})
    assert reply.status_code == 403
    # Replay has nothing left to accept.
    assert client.post("/invites/accept", json={}).status_code == 400


def test_existing_user_wrong_account_then_invited_login(client):
    owner = _register(client, "ada@example.com", "Ada Labs")
    org_id = owner["organization"]["id"]
    token = _invite_token(client, org_id, "viewer@example.com")
    client.post("/auth/logout")
    _register(client, "viewer@example.com", "Viewer Org")
    client.post("/auth/logout")

    # Owner opens the link while signed in as the wrong account.
    client.post("/auth/login", json={
        "email": "ada@example.com", "password": "correct horse battery"})
    client.get(f"/dashboard?invite_token={token}")
    assert client.post("/invites/accept", json={}).status_code == 403
    assert client.cookies.get("evalforge_pending_invite") == token

    client.post("/auth/logout")
    client.post("/auth/login", json={
        "email": "viewer@example.com",
        "password": "correct horse battery"})
    accepted = client.post("/invites/accept", json={})
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["role"] == "viewer"
    orgs = client.get("/auth/me").json()["organizations"]
    assert {o["name"]: o["role"] for o in orgs} == {
        "Viewer Org": "owner", "Ada Labs": "viewer"}


def test_invalid_preserved_invite_is_cleared(client):
    _register(client, "ada@example.com", "Ada Labs")
    client.get("/dashboard?invite_token=" + "x" * 43)
    reply = client.post("/invites/accept", json={})
    assert reply.status_code == 400
    assert "evalforge_pending_invite=" in reply.headers["set-cookie"]
    assert not client.cookies.get("evalforge_pending_invite")


def test_dashboard_retries_invite_after_auth(client):
    page = client.get("/dashboard").text
    assert "pendingInvite=false" in page
    assert "await acceptPendingInvite();load()" in page
    assert page.count("acceptPendingInvite") >= 4
    assert "selectedOrgId=d.organization.id" in page
    # The old one shot accept from the URL token is gone.
    assert "token:q.get('invite_token')" not in page
