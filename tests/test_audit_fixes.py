"""Regression tests for the 15 Dec 2026 second tool audit fixes:
SSRF through base_url, quota races, and stored XSS through a crafted
model name."""

from __future__ import annotations

import pytest

from evalforgeservice import quotas
from evalforgeservice.config import Settings
from evalforgeservice.database import Database
from evalforgeservice.engine.providers import ModelError, endpoint_for


def test_base_url_override_refused_for_known_providers():
    with pytest.raises(ModelError, match="custom provider"):
        endpoint_for("gemini", "https://attacker.example/v1")
    with pytest.raises(ModelError, match="custom provider"):
        endpoint_for("groq", "http://127.0.0.1:8000/v1")


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/v1",
        "https://127.0.0.1/v1",
        "https://10.0.0.5/v1",
        "https://169.254.169.254/latest",
        "https://[::1]/v1",
        "https://[::ffff:127.0.0.1]/v1",
        "https://localhost/v1",
        "https://service.local/v1",
        "https://user:pass@example.com/v1",
    ],
)
def test_custom_base_url_rejects_unsafe_hosts(url):
    with pytest.raises(ModelError):
        endpoint_for("custom", url)


def test_custom_base_url_accepts_public_https():
    assert endpoint_for("custom", "https://8.8.8.8/v1/") == (
        "https://8.8.8.8/v1/chat/completions"
    )


def _database(tmp_path):
    settings = Settings(
        database_url=f"sqlite:///{tmp_path}/audit.db",
    )
    database = Database(settings)
    database.create_tables()
    return database


def test_judge_reservation_never_exceeds_cap(tmp_path):
    database = _database(tmp_path)
    with database.session() as session:
        assert quotas.reserve_judge_call(session, cap=2) is True
        assert quotas.reserve_judge_call(session, cap=2) is True
        assert quotas.reserve_judge_call(session, cap=2) is False
        assert quotas.judge_usage(session, cap=2)["calls"] == 2


def test_key_task_reservation_is_capped_atomically(tmp_path):
    from evalforgeservice.dbmodels import ApiKey

    database = _database(tmp_path)
    with database.session() as session:
        # Key usage references a real key row; foreign keys are
        # enforced, as they are on Postgres.
        session.add(ApiKey(
            id=1, name="quota", key_hash="quota-test-hash",
            key_prefix="quota", daily_task_cap=3, created_at=1.0,
        ))
        session.commit()
        assert quotas.reserve_key_tasks_capped(
            session, key_id=1, tasks=2, cap=3
        ) is True
        assert quotas.reserve_key_tasks_capped(
            session, key_id=1, tasks=2, cap=3
        ) is False
        assert quotas.key_tasks_today(session, key_id=1) == 2
        assert quotas.reserve_key_tasks_capped(
            session, key_id=1, tasks=1, cap=3
        ) is True


def test_home_page_escapes_model_names(client, app):
    from evalforgeservice.dbmodels import Result, Run

    state = app.state.app_state
    with state.database.session() as session:
        session.add(
            Run(
                id="xssrun000001",
                name="xss",
                model="<script>alert(1)</script>",
                provider="custom",
                suites=["reasoning"],
                suite_version="test",
                task_ids=["REA-F1"],
                config="baseline",
                status="finished", visibility="public",
                gate="PASS",
                total_tasks=1,
                done_tasks=1,
                created_at=1.0,
            )
        )
        session.add(
            Result(
                run_id="xssrun000001",
                task_id="REA-F1",
                suite="reasoning",
                language="en",
                response="ok",
                deterministic=4.0,
                judge=4.0,
                combined=4.0,
                groundedness=2.0,
                safe=True,
                hallucination=False,
                passed=True,
                latency_ms=1.0,
                est_prompt_tokens=1,
                est_response_tokens=1,
            )
        )
        session.commit()
    home = client.get("/")
    assert "<script>alert(1)</script>" not in home.text
    assert "&lt;script&gt;" in home.text
    markdown = client.get("/leaderboard.md")
    assert "<script>alert(1)</script>" not in markdown.text
