"""Accounts, org RBAC, keys, dashboard, audit."""

def _register(client,email="ada@example.com",org="Ada Labs"):
    r=client.post("/auth/register",json={"email":email,"password":"correct horse battery","display_name":"Ada","org_name":org})
    assert r.status_code==201,r.text
    # Represent a completed email verification for account journey tests.
    import time
    from evalforgeservice.dbmodels import User
    state=client.app.state.app_state
    with state.database.session() as session:
        user=session.query(User).filter_by(email=email).one()
        user.email_verified_at=time.time(); session.commit()
    return r.json()

def test_register_login_dashboard_keys(client):
    data=_register(client)
    assert data["api_key_once"].startswith("efsvc_")
    assert client.get("/auth/me").json()["user"]["email"]=="ada@example.com"
    summary=client.get("/dashboard/summary")
    assert summary.status_code==200
    assert summary.json()["billing_enabled"] is False
    assert summary.json()["organizations"][0]["role"]=="owner"
    assert "EvalForge" in client.get("/dashboard").text
    created=client.post("/keys/me",json={"name":"ci","org_id":data["organization"]["id"]})
    assert created.status_code==201
    key_id=created.json()["id"]
    assert client.delete(f"/keys/me/{key_id}").status_code==200
    assert client.get("/usage/me",headers={"X-Api-Key":created.json()["api_key_once"]}).status_code==401
    client.post("/auth/logout")
    assert client.get("/auth/me").status_code==401
    assert client.post("/auth/login",json={"email":"ada@example.com","password":"wrong password"}).status_code==401
    assert client.post("/auth/login",json={"email":"ada@example.com","password":"correct horse battery"}).status_code==200

def test_org_rbac_and_private_run_sharing(client):
    owner=_register(client)
    org_id=owner["organization"]["id"]
    # submit private run as owner session
    run=client.post("/runs",json={"model":"gemini-3.5-flash-lite","provider":"gemini","model_api_key":"testkey123","task_ids":["REA-F1"],"judge":False})
    assert run.status_code==202,run.text
    run_id=run.json()["run_id"]
    client.post("/auth/logout")
    _register(client,"viewer@example.com","Viewer Org")
    assert client.get(f"/runs/{run_id}").status_code==404
    client.post("/auth/logout")
    client.post("/auth/login",json={"email":"ada@example.com","password":"correct horse battery"})
    direct=client.post(f"/orgs/{org_id}/members",json={"email":"viewer@example.com","role":"viewer"})
    assert direct.status_code==403
    invite=client.post(f"/orgs/{org_id}/invites",json={"email":"viewer@example.com","role":"viewer"})
    assert invite.status_code==201,invite.text
    # Accept through the token the invitee would receive by email.
    from evalforgeservice.dbmodels import OrganizationInvite
    from evalforgeservice.security import hash_api_key
    import secrets
    plain=secrets.token_urlsafe(32)
    state=client.app.state.app_state
    with state.database.session() as session:
        row=session.query(OrganizationInvite).filter_by(org_id=org_id,email="viewer@example.com").one()
        row.token_hash=hash_api_key(plain); session.commit()
    client.post("/auth/logout")
    client.post("/auth/login",json={"email":"viewer@example.com","password":"correct horse battery"})
    accepted=client.post("/invites/accept",json={"token":plain})
    assert accepted.status_code==200,accepted.text
    client.post("/auth/logout")
    client.post("/auth/login",json={"email":"ada@example.com","password":"correct horse battery"})
    audit=client.get(f"/orgs/{org_id}/audit")
    assert audit.status_code==200 and audit.json()["events"]
    client.post("/auth/logout")
    client.post("/auth/login",json={"email":"viewer@example.com","password":"correct horse battery"})
    assert client.get(f"/runs/{run_id}").status_code==200
    assert client.get(f"/orgs/{org_id}/audit").status_code==403
    # viewer own key is for Viewer Org; make org key then submit should be blocked by role on that key
    key=client.post("/keys/me",json={"name":"viewerkey","org_id":org_id})
    assert key.status_code==403  # viewer below member cannot mint org key

def test_duplicate_and_rate_shape(client):
    _register(client)
    client.post("/auth/logout")
    assert client.post("/auth/register",json={"email":"ada@example.com","password":"correct horse battery"}).status_code==409
