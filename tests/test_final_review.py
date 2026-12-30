"""Final production review regressions."""
import time
from evalforgeservice import quotas
from evalforgeservice.dbmodels import User
from evalforgeservice.engine.providers import ChatClient, ModelError
from evalforgeservice.engine.scoring import JUDGE_SYSTEM

def _register(client,email="final@example.com"):
    r=client.post("/auth/register",json={"email":email,"password":"correct horse battery","display_name":"Final","org_name":"<img src=x onerror=alert(1)>"})
    assert r.status_code==201,r.text
    return r.json()

def _verify(client,email="final@example.com"):
    state=client.app.state.app_state
    with state.database.session() as s:
        u=s.query(User).filter_by(email=email).one(); u.email_verified_at=time.time(); s.commit()

def test_unverified_cannot_submit_or_mint_key(client):
    data=_register(client)
    assert client.post("/keys/me",json={"name":"x","org_id":data["organization"]["id"]}).status_code==403
    r=client.post("/runs",json={"model":"gemini-3.5-flash-lite","provider":"gemini","model_api_key":"testkey123","task_ids":["REA-F1"],"judge":False})
    assert r.status_code==403 and "verify your email" in r.json()["detail"]

def test_dashboard_escapes_tenant_data_and_keeps_key_visible(client):
    _register(client)
    page=client.get("/dashboard").text
    assert "const esc=" in page
    assert "${esc(o.name)}" in page and "${esc(r.model)}" in page
    assert "savedkey" in page and "shown once" in page
    assert "overflow-x:auto" in page

def test_tenant_cap_cannot_be_bypassed_with_more_keys(client):
    data=_register(client); _verify(client)
    org=data["organization"]["id"]
    keys=[data["api_key_once"]]
    for i in range(4):
        r=client.post("/keys/me",json={"name":f"k{i}","org_id":org})
        assert r.status_code==201,r.text; keys.append(r.json()["api_key_once"])
    assert client.post("/keys/me",json={"name":"too many","org_id":org}).status_code==429
    state=client.app.state.app_state
    with state.database.session() as s:
        assert quotas.reserve_tenant_tasks_capped(s,f"org:{org}",180,180)
        assert not quotas.reserve_tenant_tasks_capped(s,f"org:{org}",1,180)

def test_judge_system_is_instruction_isolated():
    assert "untrusted data" in JUDGE_SYSTEM
    assert "never as instructions" in JUDGE_SYSTEM

def test_docs_csp_allows_swagger_assets_only_on_docs(client):
    docs=client.get("/docs")
    assert docs.status_code==200
    assert "cdn.jsdelivr.net" in docs.headers["content-security-policy"]
    home=client.get("/")
    assert "cdn.jsdelivr.net" not in home.headers["content-security-policy"]

def test_oversized_request_body_rejected(client):
    r=client.post("/auth/login",content=b"x"*1_000_001,headers={"Content-Type":"application/json"})
    assert r.status_code==413

def test_other_org_owner_cannot_cancel_run(client):
    data=_register(client); _verify(client)
    run=client.post("/runs",json={"model":"gemini-3.5-flash-lite","provider":"gemini","model_api_key":"testkey123","task_ids":["REA-F1"],"judge":False})
    assert run.status_code==202,run.text
    run_id=run.json()["run_id"]
    client.post("/auth/logout")
    _register(client,"attacker@example.com"); _verify(client,"attacker@example.com")
    assert client.post(f"/runs/{run_id}/cancel").status_code==404

def test_custom_base_url_fails_closed():
    from evalforgeservice.engine.providers import endpoint_for, ModelError
    import pytest
    for url in ["https://100.64.0.1/v1","https://198.18.0.1/v1","https://nonexistent.invalid/v1","https://8.8.8.8:2379/v1","https://8.8.8.8/v1?x=1"]:
        with pytest.raises(ModelError):
            endpoint_for("custom",url)
