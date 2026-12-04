"""Provider tests: model validation, endpoint building, and the
cheap key check that runs before a submission burns tasks."""

from __future__ import annotations

import urllib.error

import pytest

from evalforgeservice.engine.providers import (
    ModelError,
    endpoint_for,
    get_client,
    supported_models,
    validate_key,
    validate_model,
)


def test_validate_model_accepts_known_models():
    validate_model("gemini", "gemini-3.5-flash-lite")
    validate_model("groq", "openai/gpt-oss-120b")
    validate_model("groq", "openai/gpt-oss-20b")
    validate_model("openai", "gpt-4o")
    validate_model("custom", "anything")


def test_validate_model_rejects_unknown_provider_and_model():
    with pytest.raises(ModelError, match="unknown provider"):
        validate_model("nope", "gemini-3.5-flash-lite")
    with pytest.raises(ModelError, match="unknown model"):
        validate_model("gemini", "gpt-4o")
    with pytest.raises(ModelError, match="must not be empty"):
        validate_model("gemini", "   ")


def test_endpoint_for_custom_needs_base_url():
    with pytest.raises(ModelError, match="base_url"):
        endpoint_for("custom")
    assert endpoint_for("custom", "https://example.com/v1/") == (
        "https://example.com/v1/chat/completions"
    )
    assert endpoint_for("gemini").startswith("https://generativelanguage")


def test_get_client_rejects_missing_key():
    with pytest.raises(ModelError, match="missing API key"):
        get_client("gemini", "gemini-3.5-flash-lite", "")


def test_supported_models_lists_known_models():
    models = supported_models()
    names = {m["model"] for m in models}
    assert "gemini-3.5-flash-lite" in names
    assert "openai/gpt-oss-120b" in names
    assert all(m["provider"] and m["endpoint"] for m in models)


def test_validate_key_false_on_401(monkeypatch):
    def _raise(*args, **kwargs):
        raise urllib.error.HTTPError(
            "https://x/models", 401, "unauthorized", {}, None
        )

    monkeypatch.setattr(
        "evalforgeservice.engine.providers.urllib.request.OpenerDirector.open",
        _raise,
    )
    assert validate_key("gemini", "bad-key") is False


def test_validate_key_none_when_check_cannot_run(monkeypatch):
    def _raise(*args, **kwargs):
        raise urllib.error.URLError("no route to host")

    monkeypatch.setattr(
        "evalforgeservice.engine.providers.urllib.request.OpenerDirector.open",
        _raise,
    )
    assert validate_key("gemini", "some-key") is None


def test_validate_key_true_on_200(monkeypatch):
    class _Reply:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(
        "evalforgeservice.engine.providers.urllib.request.OpenerDirector.open",
        lambda self, *a, **k: _Reply(),
    )
    assert validate_key("gemini", "good-key") is True
