"""The judge: an LLM judge behind Sherif's daily cap.

The judge is the only model call the service pays for out of Sherif's
free quota, so every call is counted per UTC day and the service
refuses to spend more than the cap. When the cap is spent, judged
runs are refused at submission with a plain message, and a run that
is already going falls back to deterministic scoring instead of
failing. A judge verdict is never invented: when the judge cannot
answer, the result says so with judge_ok false.

Gemini is the primary judge and Groq is the fallback, the same
pairing evalforge uses. A failed primary call tries the fallback
once before giving up.
"""

from __future__ import annotations

import threading

from . import quotas
from .config import Settings
from .database import Database
from .engine.providers import (
    ModelError,
    get_judge_client,
    judge_api_key,
    to_model_call,
)


class JudgeQuotaExhausted(RuntimeError):
    """The judge daily cap is spent. The caller must not retry today."""


class JudgeService:
    """Builds judge callables for the runner, with the daily cap
    enforced on every call and a fallback judge on failure."""

    def __init__(self, settings: Settings, database: Database):
        self.settings = settings
        self.database = database
        self._lock = threading.Lock()

    def available(self) -> bool:
        """True when at least one judge key resolves."""
        for provider in ("gemini", "groq"):
            try:
                judge_api_key(provider, self.settings)
                return True
            except ModelError:
                continue
        return False

    def primary_model(self) -> str:
        return self.settings.judge_model

    def usage(self) -> dict:
        with self.database.session() as session:
            return quotas.judge_usage(session, self.settings.judge_daily_cap)

    def can_spend(self, needed: int) -> bool:
        with self.database.session() as session:
            return quotas.judge_can_spend(
                session, self.settings.judge_daily_cap, needed
            )

    def _record_call(self) -> None:
        with self.database.session() as session:
            quotas.record_judge_call(session, self.settings.judge_daily_cap)

    def _check_quota(self) -> None:
        with self._lock:
            if not self.can_spend(1):
                raise JudgeQuotaExhausted(
                    "judge daily cap reached, judged runs resume tomorrow. "
                    "Submit with judge=false for deterministic scoring only."
                )

    def _one_call(self, model: str, prompt: str, system, max_tokens: int):
        """One judge call against one model, counted when made."""
        self._check_quota()
        client = get_judge_client(model, self.settings)
        call = to_model_call(client)
        result = call(prompt, system, max_tokens)
        self._record_call()
        return result

    def callable(self, primary_model: str | None = None):
        """A runner ModelCall for the judge, with fallback. Raises
        JudgeQuotaExhausted when the cap is spent, so the runner
        falls back to deterministic scoring for that task."""
        primary = primary_model or self.settings.judge_model
        fallback = self.settings.judge_fallback_model

        def judge_call(prompt: str, system, max_tokens: int):
            try:
                return self._one_call(primary, prompt, system, max_tokens)
            except JudgeQuotaExhausted:
                raise
            except Exception:
                if fallback and fallback != primary:
                    return self._one_call(
                        fallback, prompt, system, max_tokens
                    )
                raise

        return judge_call
