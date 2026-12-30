"""QA safe fixes: no sensitive echo, no account enumeration, honest
links and labels, and a run specific PDF report."""
from evalforgeservice.api import routes_accounts
from evalforgeservice.services.report import build_report, report_pdf


def _capture_mail(monkeypatch, result=True):
    sent = []

    def fake(settings, to, subject, body):
        sent.append((to, subject, body))
        return result

    monkeypatch.setattr(routes_accounts, "send_email", fake)
    return sent


def _register(client, email="qa@example.com"):
    reply = client.post("/auth/register", json={
        "email": email, "password": "correct horse battery",
        "display_name": "QA", "org_name": "QA Labs"})
    assert reply.status_code == 201, reply.text
    return reply.json()


def test_validation_errors_never_echo_submitted_secrets(client, submitter_headers):
    secret = "shortsecret"
    reply = client.post("/auth/register", json={
        "email": "qa@example.com", "password": "tiny",
        "display_name": secret})
    assert reply.status_code == 422
    assert secret not in reply.text
    for error in reply.json()["detail"]:
        assert "input" not in error and "ctx" not in error
        assert set(error) <= {"type", "loc", "msg"}
    # A too short provider key must not come back either.
    reply = client.post("/runs", json={
        "model": "m", "provider": "gemini", "model_api_key": "k3y",
        "suites": ["reasoning"]}, headers=submitter_headers)
    assert reply.status_code == 422
    assert "k3y" not in reply.text
    assert all("input" not in e and "ctx" not in e
               for e in reply.json()["detail"])


def test_password_reset_reply_identical_known_and_unknown(
        client, monkeypatch):
    sent = _capture_mail(monkeypatch)
    _register(client)
    known = client.post("/auth/password-reset/request",
                        json={"email": "qa@example.com"})
    unknown = client.post("/auth/password-reset/request",
                          json={"email": "missing@example.com"})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()
    assert "email_sent" not in known.json()
    # Only the real account actually got mail.
    assert [to for to, subject, body in sent
            if "Reset" in subject] == ["qa@example.com"]


def test_resend_verification_reply_identical_known_and_unknown(
        client, monkeypatch):
    _capture_mail(monkeypatch)
    _register(client)  # registered but not yet verified
    known = client.post("/auth/resend-verification",
                        json={"email": "qa@example.com"})
    unknown = client.post("/auth/resend-verification",
                          json={"email": "missing@example.com"})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()
    assert "email_sent" not in known.json()


def test_dashboard_pricing_and_legal_links_reachable_signed_out(client):
    page = client.get("/dashboard").text
    assert 'href="/plans">Pricing</a>' in page
    assert 'href="/pricing"' not in page
    for href, label in [("/terms", "Terms"), ("/privacy", "Privacy"),
                        ("/refund", "Refunds"), ("/contact", "Contact")]:
        assert f'href="{href}">{label}</a>' in page
    # The footer sits outside the signed in app section, so the
    # links show on the auth view too.
    assert page.index('aria-label="Pricing, legal and contact pages"') \
        > page.index('id="app"')
    # Reset and resend show the identical server note, never a
    # sent or not sent branch that would enumerate accounts.
    assert "Reset email sent." not in page
    assert "Verification email could not be sent yet." not in page


def test_home_empty_leaderboard_state(client):
    page = client.get("/").text
    assert "No public runs yet." in page
    assert "no public runs yet" in page  # caption says so too
    assert '<td colspan="9">' in page


def test_calibration_workbench_scroll_containers_overflow(client):
    page = client.get("/calibration/workbench").text
    assert ".scroll { overflow-x: auto; }" in page
    assert 'class="scroll"' in page


def test_select_suites_label_and_cap(client):
    page = client.get("/dashboard").text
    assert "Select all suites</button>" not in page
    assert 'id="selectallbtn"' in page
    assert "Select suites up to the ${maxTasksPerRun} task limit" in page
    # Selection stops at the cap instead of building an unsubmittable run.
    assert "total+(bySuite[x.value]||0)<=maxTasksPerRun" in page


def test_oversized_body_413_carries_security_headers(client):
    reply = client.post("/auth/login", content=b"x" * 1_000_001,
                        headers={"Content-Type": "application/json"})
    assert reply.status_code == 413
    assert reply.headers["x-content-type-options"] == "nosniff"
    assert reply.headers["x-frame-options"] == "DENY"
    assert reply.headers["referrer-policy"] == "no-referrer"
    assert "content-security-policy" in reply.headers
    assert "strict-transport-security" in reply.headers
    assert "x-request-id" in reply.headers


def _row(task_id="a", suite="multilingual", language="yo"):
    return {"task_id": task_id, "suite": suite, "language": language,
            "combined": 3, "passed": True, "safe": True,
            "hallucination": False, "error": False, "latency_ms": 5.0,
            "judge_reason": "fine"}


def test_report_limitations_are_run_specific():
    run = {"id": "r1", "name": "partial", "model": "m",
           "provider": "groq", "config": "baseline",
           "status": "interrupted", "visibility": "private",
           "suites": ["multilingual"], "suite_version": "v9",
           "judge_model": "judge-x", "judge_enabled": True,
           "created_at": 1.0, "finished_at": None, "total_tasks": 80}
    report = build_report(run, [_row()], [], None)
    limits = " ".join(report["limitations"])
    assert report["limits"] == report["limitations"]
    assert "1 of 80 tasks" in limits
    assert "interrupted" in limits
    assert "multilingual" in limits
    assert "judge-x" in limits
    assert "No blind human reviews" in limits
    assert "Yoruba or Nigerian Pidgin" in limits
    assert report["human_reviews"]["count"] == 0

    english = build_report(
        {**run, "status": "finished", "total_tasks": 1,
         "judge_enabled": False, "suites": ["reasoning"]},
        [_row(suite="reasoning", language="en")],
        [{"human_score": 3}] * 12, {"passed": True})
    limits = " ".join(english["limitations"])
    assert "Yoruba" not in limits
    assert "judge was disabled" in limits
    assert "Partial run" not in limits


def test_pdf_report_has_methodology_human_count_and_limitations():
    run = {"id": "r1", "name": "demo", "model": "m", "provider": "groq",
           "config": "hardened", "status": "finished",
           "visibility": "private", "suites": ["reasoning", "safety"],
           "suite_version": "v9", "judge_model": "judge-x",
           "judge_enabled": True, "created_at": 1.0,
           "finished_at": 2.0, "total_tasks": 1}
    report = build_report(run, [_row(suite="reasoning", language="en")],
                          [{"human_score": 3}, {"human_score": 4}], None)
    # Empty font path forces the core font so text stays searchable.
    pdf = report_pdf(report, font_path="")
    assert pdf.startswith(b"%PDF-")
    for text in [b"Methodology", b"reasoning, safety", b"v9",
                 b"hardened", b"judge-x", b"Blind human reviews: 2",
                 b"Limitations", b"Only 2 blind human review"]:
        assert text in pdf, text
