"""Dashboard run submission, organisation switcher and session safety."""

import secrets
import time


def _register(client, email="ada@example.com", org="Ada Labs"):
    reply = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "correct horse battery",
            "display_name": "Ada",
            "org_name": org,
        },
    )
    assert reply.status_code == 201, reply.text
    from evalforgeservice.dbmodels import User

    state = client.app.state.app_state
    with state.database.session() as session:
        user = session.query(User).filter_by(email=email).one()
        user.email_verified_at = time.time()
        session.commit()
    return reply.json()


def _payload(**overrides):
    payload = {
        "name": "dashboard check",
        "model": "gemini-3.5-flash-lite",
        "provider": "gemini",
        "model_api_key": "testkey123",
        "suites": ["reasoning"],
        "judge": False,
        "public": False,
    }
    payload.update(overrides)
    return payload


def test_dashboard_has_complete_run_form(client):
    page = client.get("/dashboard")
    assert page.status_code == 200
    text = page.text
    for marker in (
        'id="orgswitch"',
        'id="provider"',
        'id="model"',
        'id="byok" type="password"',
        'autocomplete="off"',
        'id="suites"',
        'id="judge" type="checkbox" checked',
        'id="publicrun" type="checkbox"',
        "Submit private run",
        "Weakest tasks",
        "data-cancel-run",
        "pollStatus(runId,generation,3000)",
        "X-EvalForge-Org-Id",
        "never saved in this browser",
    ):
        assert marker in text
    assert "localStorage.setItem('evalforge.byok'" not in text
    assert "Submit through the API with your key" not in text


def test_session_submit_uses_selected_organisation(client, fake_providers):
    owner = _register(client)
    first_org = owner["organization"]["id"]
    second = client.post("/orgs", json={"name": "Second Labs"})
    assert second.status_code == 201, second.text
    second_org = second.json()["id"]

    reply = client.post(
        "/runs",
        json=_payload(),
        headers={"X-EvalForge-Org-Id": str(second_org)},
    )
    assert reply.status_code == 202, reply.text
    assert reply.json()["visibility"] == "private"
    run_id = reply.json()["run_id"]

    from evalforgeservice.dbmodels import Run

    state = client.app.state.app_state
    with state.database.session() as session:
        run = session.get(Run, run_id)
        assert run.org_id == second_org
        assert run.created_by_user_id is not None

    selected = client.get(f"/dashboard/summary?org_id={second_org}")
    assert selected.status_code == 200
    assert [r["id"] for r in selected.json()["runs"]] == [run_id]
    other = client.get(f"/dashboard/summary?org_id={first_org}")
    assert other.json()["runs"] == []


def test_public_toggle_and_cancel_from_session(client, fake_providers):
    _register(client)
    reply = client.post("/runs", json=_payload(public=True))
    assert reply.status_code == 202, reply.text
    assert reply.json()["visibility"] == "public"
    run_id = reply.json()["run_id"]

    cancelled = client.post(f"/runs/{run_id}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "failed"
    assert client.post(f"/runs/{run_id}/cancel").status_code == 409


def test_nonmember_org_and_cross_site_session_are_refused(
    client, fake_providers
):
    _register(client)
    assert client.get("/dashboard/summary?org_id=999999").status_code == 404
    assert client.post(
        "/runs",
        json=_payload(),
        headers={"X-EvalForge-Org-Id": "999999"},
    ).status_code == 404
    assert client.post(
        "/runs",
        json=_payload(),
        headers={"Origin": "https://evil.example"},
    ).status_code == 403
    assert client.post(
        "/runs",
        json=_payload(),
        headers={"Sec-Fetch-Site": "cross-site"},
    ).status_code == 403
    same_site = client.post(
        "/runs",
        json=_payload(),
        headers={"Origin": "http://testserver"},
    )
    assert same_site.status_code == 202, same_site.text


def test_api_key_cannot_be_moved_by_org_header(client, fake_providers):
    owner = _register(client)
    first_org = owner["organization"]["id"]
    second_org = client.post("/orgs", json={"name": "Second Labs"}).json()["id"]
    reply = client.post(
        "/runs",
        json=_payload(),
        headers={
            "X-Api-Key": owner["api_key_once"],
            "X-EvalForge-Org-Id": str(second_org),
        },
    )
    assert reply.status_code == 202, reply.text

    from evalforgeservice.dbmodels import Run

    state = client.app.state.app_state
    with state.database.session() as session:
        assert session.get(Run, reply.json()["run_id"]).org_id == first_org


def test_viewer_cannot_submit_in_selected_org(client, fake_providers):
    owner = _register(client)
    org_id = owner["organization"]["id"]
    client.post("/auth/logout")
    _register(client, "viewer@example.com", "Viewer Org")
    client.post("/auth/logout")
    client.post(
        "/auth/login",
        json={"email": "ada@example.com", "password": "correct horse battery"},
    )
    invite = client.post(
        f"/orgs/{org_id}/invites",
        json={"email": "viewer@example.com", "role": "viewer"},
    )
    assert invite.status_code == 201, invite.text

    from evalforgeservice.dbmodels import OrganizationInvite
    from evalforgeservice.security import hash_api_key

    plain = secrets.token_urlsafe(32)
    state = client.app.state.app_state
    with state.database.session() as session:
        row = (
            session.query(OrganizationInvite)
            .filter_by(org_id=org_id, email="viewer@example.com")
            .one()
        )
        row.token_hash = hash_api_key(plain)
        session.commit()

    client.post("/auth/logout")
    client.post(
        "/auth/login",
        json={
            "email": "viewer@example.com",
            "password": "correct horse battery",
        },
    )
    assert client.post("/invites/accept", json={"token": plain}).status_code == 200
    assert client.get(f"/dashboard/summary?org_id={org_id}").status_code == 200
    reply = client.post(
        "/runs",
        json=_payload(),
        headers={"X-EvalForge-Org-Id": str(org_id)},
    )
    assert reply.status_code == 403, reply.text


def test_selected_org_provisions_workspace_key_for_quota(
    client, fake_providers
):
    _register(client)
    second_org = client.post("/orgs", json={"name": "Second Labs"}).json()["id"]
    reply = client.post(
        "/runs",
        json=_payload(),
        headers={"X-EvalForge-Org-Id": str(second_org)},
    )
    assert reply.status_code == 202, reply.text

    from evalforgeservice.dbmodels import ApiKey, Run, TenantUsage
    from evalforgeservice.quotas import today_utc

    state = client.app.state.app_state
    with state.database.session() as session:
        run = session.get(Run, reply.json()["run_id"])
        creator = session.get(ApiKey, run.created_by_key_id)
        assert creator.org_id == second_org
        assert creator.name == "dashboard"
        tenant = session.get(TenantUsage, (f"org:{second_org}", today_utc()))
        assert tenant is not None and tenant.tasks_submitted == 1


def test_cross_site_account_mutations_are_refused(client):
    _register(client)
    headers = {"Origin": "https://evil.example"}
    assert client.post(
        "/orgs", json={"name": "Evil Labs"}, headers=headers
    ).status_code == 403
    assert client.post(
        "/keys/me", json={"name": "evil"}, headers=headers
    ).status_code == 403
    assert client.post("/auth/logout", headers=headers).status_code == 403
    assert client.get("/auth/me").status_code == 200


def test_suites_publish_run_limit(client):
    reply = client.get("/suites")
    assert reply.status_code == 200
    assert reply.json()["max_tasks_per_run"] == 180


def test_completed_run_refresh_uses_detail_run_id(client, fake_providers):
    """Regression: detail payload names the id run_id, not id.

    The dashboard Refresh button, report links and cancel button in
    run detail read r.id, so Refresh after completion targeted
    /runs/undefined and the detail could not reload.
    """
    _register(client)
    reply = client.post("/runs", json=_payload())
    assert reply.status_code == 202, reply.text
    run_id = reply.json()["run_id"]

    from evalforgeservice.dbmodels import Run

    state = client.app.state.app_state
    with state.database.session() as session:
        run = session.get(Run, run_id)
        run.status = "finished"
        run.done_tasks = run.total_tasks
        session.commit()

    detail = client.get(f"/runs/{run_id}")
    assert detail.status_code == 200, detail.text
    payload = detail.json()
    assert payload["run"]["run_id"] == run_id
    assert payload["run"]["total_tasks"] == payload["run"]["done_tasks"] > 0
    assert "id" not in payload["run"]

    page = client.get("/dashboard").text
    assert "const runId=r.run_id||r.id" in page
    assert 'data-view-run="${esc(runId)}">Refresh' in page
    assert "/runs/${encodeURIComponent(runId)}/report.json" in page
    assert "/runs/${encodeURIComponent(runId)}/report.pdf" in page
    assert 'data-view-run="${esc(r.id)}">Refresh' not in page
    # A malformed detail or status payload must fail with a readable
    # retry message, never "Cannot read properties of undefined".
    assert "typeof r.total_tasks!=='number'" in page
