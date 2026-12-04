"""Auth tests: keys are required, unknown or revoked keys fail,
admin endpoints need an admin key, and a created key is shown once
and stored only as a hash."""

from __future__ import annotations

from evalforgeservice.dbmodels import ApiKey
from evalforgeservice.security import hash_api_key


def test_run_submission_without_key_is_401(client, submitter_key):
    reply = client.post(
        "/runs",
        json={
            "model": "gemini-3.5-flash-lite",
            "provider": "gemini",
            "model_api_key": "test-key-12345678",
            "task_ids": ["REA-F1"],
        },
    )
    assert reply.status_code == 401


def test_run_submission_with_unknown_key_is_401(client):
    reply = client.post(
        "/runs",
        json={
            "model": "gemini-3.5-flash-lite",
            "provider": "gemini",
            "model_api_key": "test-key-12345678",
            "task_ids": ["REA-F1"],
        },
        headers={"X-Api-Key": "efsvc_nope_0123456789abcdef"},
    )
    assert reply.status_code == 401


def test_admin_endpoint_with_submitter_key_is_403(client, submitter_headers):
    reply = client.get("/admin/stats", headers=submitter_headers)
    assert reply.status_code == 403


def test_admin_endpoint_without_key_is_401(client):
    assert client.get("/admin/stats").status_code == 401


def test_created_key_is_plaintext_once_and_hash_stored(
    client, admin_headers, app
):
    reply = client.post(
        "/admin/keys",
        json={"name": "once", "daily_task_cap": 10},
        headers=admin_headers,
    )
    assert reply.status_code == 201
    data = reply.json()
    assert data["key"].startswith("efsvc_")
    assert data["key_prefix"] == data["key"][:12]
    state = app.state.app_state
    with state.database.session() as session:
        row = session.get(ApiKey, data["id"])
        assert row is not None
        assert row.key_hash == hash_api_key(data["key"])
        assert row.key_hash != data["key"]
    second = client.get("/admin/keys", headers=admin_headers).json()
    listed = [k for k in second["keys"] if k["id"] == data["id"]][0]
    assert "key" not in listed


def test_revoked_key_is_refused(client, admin_headers, submitter_key,
                                submitter_headers):
    listed = client.get("/admin/keys", headers=admin_headers).json()["keys"]
    target = [k for k in listed if k["name"] == "tester"][0]
    revoke = client.delete(
        f"/admin/keys/{target['id']}", headers=admin_headers
    )
    assert revoke.status_code == 200
    assert revoke.json()["is_active"] is False
    reply = client.post(
        "/runs",
        json={
            "model": "gemini-3.5-flash-lite",
            "provider": "gemini",
            "model_api_key": "test-key-12345678",
            "task_ids": ["REA-F1"],
        },
        headers=submitter_headers,
    )
    assert reply.status_code == 401


def test_revoke_twice_is_conflict(client, admin_headers, submitter_key):
    listed = client.get("/admin/keys", headers=admin_headers).json()["keys"]
    target = [k for k in listed if k["name"] == "tester"][0]
    assert client.delete(
        f"/admin/keys/{target['id']}", headers=admin_headers
    ).status_code == 200
    assert client.delete(
        f"/admin/keys/{target['id']}", headers=admin_headers
    ).status_code == 409


def test_revoke_unknown_key_is_404(client, admin_headers):
    assert client.delete(
        "/admin/keys/999999", headers=admin_headers
    ).status_code == 404


def test_admin_can_create_admin_key(client, admin_headers):
    reply = client.post(
        "/admin/keys",
        json={"name": "second admin", "daily_task_cap": 1000,
              "is_admin": True},
        headers=admin_headers,
    )
    assert reply.status_code == 201
    assert reply.json()["is_admin"] is True
    stats = client.get(
        "/admin/stats", headers={"X-Api-Key": reply.json()["key"]}
    )
    assert stats.status_code == 200
