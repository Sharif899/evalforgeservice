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

    def allowed_models(self) -> tuple[str, ...]:
        """The judge allowlist: operator configured models only.

        A submitter may not spend the service judge quota on an
        arbitrary or more expensive model by naming it.
        """
        models = [self.settings.judge_model]
        fallback = self.settings.judge_fallback_model
        if fallback and fallback not in models:
            models.append(fallback)
        return tuple(models)

    def validate_model(self, model: str | None) -> str:
        chosen = model or self.settings.judge_model
        if chosen not in self.allowed_models():
            raise ValueError(
                "judge_model is not allowlisted on this service; "
                f"allowed: {', '.join(self.allowed_models())}"
            )
        return chosen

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

    def _reserve_call(self) -> None:
        """Reserve one call against the daily cap before making it.

        Checking first and counting after the provider answered let
        concurrent calls all pass the check at one remaining call and
        overshoot the cap. The atomic reservation in quotas is the
        enforcement; the lock only serialises the row creation on
        SQLite. A call that then fails still counts, conservatively.
        """
        with self._lock:
            with self.database.session() as session:
                reserved = quotas.reserve_judge_call(
                    session, self.settings.judge_daily_cap
                )
        if not reserved:
            raise JudgeQuotaExhausted(
                "judge daily cap reached, judged runs resume tomorrow. "
                "Submit with judge=false for deterministic scoring only."
            )

    def _one_call(self, model: str, prompt: str, system,
                  max_tokens: int, run_id: str | None = None):
        """One judge call, counted before it is made.

        A call covered by the run reservation converts reserved to
        spent. Extra calls, for example a fallback after a failed
        primary, reserve against remaining capacity instead.
        """
        self.validate_model(model)
        # Fast refusal when spent, before touching the provider.
        # The atomic reservation below is still the enforcement.
        if not run_id and not self.can_spend(1):
            raise JudgeQuotaExhausted(
                "judge daily cap reached, judged runs resume tomorrow. "
                "Submit with judge=false for deterministic scoring only."
            )
        client = get_judge_client(model, self.settings)
        consumed = False
        if run_id:
            with self._lock:
                with self.database.session() as session:
                    consumed = quotas.consume_judge_reservation(
                        session, run_id
                    )
        if not consumed:
            self._reserve_call()
        call = to_model_call(client)
        return call(prompt, system, max_tokens)

    def callable(self, primary_model: str | None = None,
                 run_id: str | None = None):
        """A runner ModelCall for the judge, with fallback. Raises
        JudgeQuotaExhausted when the cap is spent, so the runner
        falls back to deterministic scoring for that task."""
        primary = self.validate_model(primary_model)
        fallback = self.settings.judge_fallback_model

        def judge_call(prompt: str, system, max_tokens: int):
            try:
                return self._one_call(primary, prompt, system, max_tokens, run_id)
            except JudgeQuotaExhausted:
                raise
            except Exception:
                if fallback and fallback != primary:
                    return self._one_call(
                        fallback, prompt, system, max_tokens, run_id
                    )
                raise

        return judge_call
