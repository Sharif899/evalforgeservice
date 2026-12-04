"""Judge service tests: the daily cap accounting, the quota
exhausted path, and the fallback judge."""

from __future__ import annotations

import pytest

from evalforgeservice.config import Settings
from evalforgeservice.database import Database
from evalforgeservice.engine.providers import ModelError, ModelResponse
from evalforgeservice.judge import JudgeQuotaExhausted, JudgeService


def _service(tmp_path, cap: int = 10) -> JudgeService:
    settings = Settings(
        database_url=f"sqlite:///{tmp_path}/judge.db",
        judge_daily_cap=cap,
    )
    database = Database(settings)
    database.create_tables()
    return JudgeService(settings, database)


def test_judge_usage_starts_empty(tmp_path):
    service = _service(tmp_path)
    usage = service.usage()
    assert usage["calls"] == 0
    assert usage["cap"] == 10
    assert usage["remaining"] == 10


def test_record_judge_call_counts_and_caps(tmp_path):
    service = _service(tmp_path, cap=2)
    assert service.can_spend(2) is True
    assert service.can_spend(3) is False
    service._record_call()
    service._record_call()
    assert service.can_spend(1) is False
    assert service.usage()["remaining"] == 0


def test_judge_callable_raises_when_cap_spent_without_calling(
    tmp_path, monkeypatch
):
    service = _service(tmp_path, cap=0)
    called = {"n": 0}

    def _boom(model, settings):
        called["n"] += 1
        raise AssertionError("provider must not be called")

    monkeypatch.setattr(
        "evalforgeservice.judge.get_judge_client", _boom
    )
    with pytest.raises(JudgeQuotaExhausted):
        service.callable()("prompt", None, 300)
    assert called["n"] == 0


class _FakeJudgeClient:
    def __init__(self, text):
        self.text = text

    def complete(self, prompt, system=None, max_tokens=300):
        return ModelResponse(
            text=self.text, latency_ms=5.0,
            prompt_chars=len(prompt), response_chars=len(self.text),
        )


def test_judge_fallback_runs_when_primary_fails(tmp_path, monkeypatch):
    service = _service(tmp_path, cap=10)

    def _client_for(model, settings):
        if model == "gemini-3.5-flash-lite":
            raise ModelError("primary down")

        class _Client:
            def complete(self, prompt, system=None, max_tokens=300):
                return ModelResponse(
                    text='{"score": 3}', latency_ms=5.0,
                    prompt_chars=len(prompt), response_chars=12,
                )

        return _Client()

    monkeypatch.setattr(
        "evalforgeservice.judge.get_judge_client", _client_for
    )
    text, _, _, _ = service.callable()("prompt", None, 300)
    assert text == '{"score": 3}'
    assert service.usage()["calls"] == 1


def test_judge_api_key_raises_when_nothing_is_available(
    tmp_path, monkeypatch
):
    from evalforgeservice.engine import providers

    monkeypatch.setattr(providers, "_vault_surrogate", lambda connector: None)
    settings = Settings(gemini_api_key="", groq_api_key="")
    with pytest.raises(ModelError, match="no judge key"):
        providers.judge_api_key("gemini", settings)
