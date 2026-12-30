"""Controlled beta feedback, interest, monitoring and isolation."""
import time
from evalforgeservice.dbmodels import User


def _register(client, email):
    r = client.post("/auth/register", json={
        "email": email, "password": "correct horse battery",
        "display_name": "Beta", "org_name": "Beta Labs"})
    assert r.status_code == 201, r.text
    state = client.app.state.app_state
    with state.database.session() as session:
        user = session.query(User).filter_by(email=email).one()
        user.email_verified_at = time.time()
        session.commit()
    return r.json()


def test_feedback_requires_auth_and_rejects_secrets(client):
    assert client.post("/beta/feedback", json={
        "category": "bug", "message": "The dashboard button did nothing"}
    ).status_code == 401
    _register(client, "beta1@example.com")
    bad = client.post("/beta/feedback", json={
        "category": "bug",
        "message": "my key efsvc_1234567890abcdef leaked here"})
    assert bad.status_code == 422
    ok = client.post("/beta/feedback", json={
        "category": "usability", "rating": 4, "page": "/dashboard",
        "message": "Submitting a run from the dashboard was not obvious"})
    assert ok.status_code == 201, ok.text
    assert "Beta feedback" in client.get("/dashboard").text


def test_feedback_run_must_belong_to_actor(client):
    _register(client, "owner@example.com")
    run = client.post("/runs", json={
        "model": "gemini-3.5-flash-lite", "provider": "gemini",
        "model_api_key": "testkey123", "task_ids": ["REA-F1"],
        "judge": False})
    assert run.status_code == 202, run.text
    run_id = run.json()["run_id"]
    client.post("/auth/logout")
    _register(client, "other@example.com")
    assert client.get(f"/runs/{run_id}").status_code == 404
    assert client.post("/beta/feedback", json={
        "category": "bug", "run_id": run_id,
        "message": "Trying to attach feedback to another user run"}
    ).status_code == 404


def test_interest_is_manual_and_deduplicated(client, admin_headers):
    payload = {"email": "dev@example.com", "name": "Dev Example",
               "role": "ai_developer", "organisation": "Example AI",
               "use_case": "Evaluate our support assistant before release"}
    first = client.post("/beta/interest", json=payload)
    assert first.status_code == 201, first.text
    second = client.post("/beta/interest", json=payload)
    assert second.status_code == 201
    assert second.json()["id"] == first.json()["id"]
    assert "manual" in second.json()["note"]
    assert client.get("/admin/beta/interest").status_code == 401
    rows = client.get("/admin/beta/interest", headers=admin_headers)
    assert rows.status_code == 200
    assert len(rows.json()["interest"]) == 1


def test_admin_beta_summary_has_no_run_content(client, admin_headers):
    _register(client, "beta2@example.com")
    client.post("/beta/feedback", json={
        "category": "feature",
        "message": "Please add a dashboard run submission form soon"})
    assert client.get("/admin/beta/summary").status_code == 401
    summary = client.get("/admin/beta/summary", headers=admin_headers)
    assert summary.status_code == 200, summary.text
    data = summary.json()
    assert data["feedback_by_category"]["feature"] == 1
    assert data["users_total"] >= 1
    assert "message" not in str(data)
    feedback = client.get("/admin/beta/feedback", headers=admin_headers)
    assert feedback.json()["feedback"][0]["category"] == "feature"
