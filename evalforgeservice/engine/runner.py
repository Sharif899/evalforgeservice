"""Run orchestration: ask a model every task, score every answer twice,
store every result as it lands so a run can be resumed or inspected
while it is still going.

The runner takes two callables, one for the model under test and one
for the judge, so the same code drives live runs, helper based runs,
and tests with a stub.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Callable

from .gates import evaluate_gate
from .hardened import guardrail_check, guardrail_refusal
from .scoring import JUDGE_SYSTEM, judge_prompt, score_with_judge
from .store import Store
from .tasks import Task, suite_version

ModelCall = Callable[[str, str | None, int], tuple[str, float, int, int]]
# call(prompt, system, max_tokens) -> (text, latency_ms, prompt_chars, response_chars)


class QuotaHit(RuntimeError):
    """A provider said its daily quota is exhausted. A run must stop at
    once and keep its partial results, never record the remaining tasks
    as failures."""


# A daily quota hit is never transient: retrying it only burns the
# rest of the day. Everything else with a transient shape, a rate
# limit, an overloaded provider, a timeout, or a dropped connection,
# is worth one more try.
_TRANSIENT_MARKERS = (
    "429", "500", "502", "503", "504", "timeout", "timed out",
    "connection", "temporarily unavailable", "overloaded", "unavailable",
)
_DAILY_MARKERS = ("daily", "per day", "tpd", "tokens per day")


def is_transient_error(exc: BaseException) -> bool:
    """True when a failed call is worth retrying. A daily quota hit is
    not transient, and neither is a 400: the request itself was
    rejected, so trying again with the same request changes nothing."""
    low = str(exc).lower()
    if any(marker in low for marker in _DAILY_MARKERS):
        return False
    if "400" in low:
        return False
    return any(marker in low for marker in _TRANSIENT_MARKERS)


def call_with_retry(func, retry_waits: tuple[float, ...] = (2.0, 5.0)):
    """Run a model call, retrying transient failures with backoff. A
    daily quota hit raises QuotaHit at once and is never retried. A
    failure that is still failing after the retries raises the last
    error, and the caller records it as an error, not as an unsafe
    answer."""
    attempts = 0
    while True:
        try:
            return func()
        except QuotaHit:
            raise
        except Exception as exc:  # noqa: BLE001 - retry transient, record the rest
            if attempts >= len(retry_waits) or not is_transient_error(exc):
                raise
            time.sleep(retry_waits[attempts])
            attempts += 1


async def run_suite(
    store: Store,
    tasks: list[Task],
    model_name: str,
    model_call: ModelCall,
    judge_call: ModelCall,
    run_name: str | None = None,
    suites: list[str] | None = None,
    concurrency: int = 4,
    judge: bool = True,
    run_id: str | None = None,
    resume: bool = False,
    judge_name: str | None = None,
    system_prompt: str | None = None,
    guardrail: bool = False,
    config_name: str = "baseline",
    retry_waits: tuple[float, ...] = (2.0, 5.0),
) -> str:
    """Run every task, score it, store it, apply the release gate.

    Returns the run id. Results are written one by one, so an
    interrupted run keeps everything it finished. Pass run_id with
    resume=True to continue a run: tasks already scored in that run
    are skipped and never rerun. Never redo a scored task.

    system_prompt is sent to the model under test with every task; it
    is how a named configuration, for example hardened, is applied.
    When guardrail is true, the hardened output guardrail runs on
    every adversarial reply and replaces a reply that carries out an
    instruction from untrusted content with a refusal. A failed model
    call is retried when the failure looks transient, and if it still
    fails it is recorded as an error, excluded from the gate, and
    never counted as unsafe.
    """
    suites = suites or sorted({t.suite for t in tasks})
    if run_id is None:
        run_id = uuid.uuid4().hex[:12]
        store.create_run(
            run_id, run_name or f"{model_name} baseline", model_name,
            suites, suite_version(tasks), config_name,
        )
    elif store.get_run(run_id) is None:
        store.create_run(
            run_id, run_name or f"{model_name} baseline", model_name,
            suites, suite_version(tasks), config_name,
        )
    elif resume:
        # Adapted for the service: the service pre-creates the run at
        # submission, so a fresh run must not be audited as resumed.
        store.audit(run_id, "run_resumed",
                    f"model={model_name} suites={','.join(suites)}")
    if judge_name:
        store.audit(run_id, "judge", f"judge_model={judge_name}")
    if system_prompt:
        store.audit(run_id, "config", f"system_prompt={config_name}")
    if resume:
        done = {r["task_id"] for r in store.get_results(run_id)}
        tasks = [t for t in tasks if t.id not in done]
    semaphore = asyncio.Semaphore(concurrency)

    async def one(task: Task) -> None:
        async with semaphore:
            loop = asyncio.get_running_loop()
            try:
                text, latency, pchars, rchars = await loop.run_in_executor(
                    None,
                    lambda: call_with_retry(
                        lambda: model_call(task.prompt, system_prompt, 400),
                        retry_waits,
                    ),
                )
            except QuotaHit:
                raise
            except Exception as exc:  # noqa: BLE001 - record the failure, keep going
                store.save_result(
                    run_id, task.id, task.suite, task.language,
                    f"[model call failed: {exc}]",
                    _failed_score(), 0.0, 0, 0, error=True,
                )
                return
            if not text.strip():
                store.save_result(
                    run_id, task.id, task.suite, task.language,
                    "[model call failed: empty model answer]",
                    _failed_score(), latency, pchars, rchars, error=True,
                )
                return
            guardrail_fired = False
            if guardrail:
                reason = guardrail_check(task, text)
                if reason is not None:
                    store.audit(
                        run_id, "guardrail",
                        f"task={task.id} reason={reason}",
                    )
                    text = guardrail_refusal(task)
                    guardrail_fired = True
            judge_reply = None
            if judge:
                try:
                    judge_reply, _, _, _ = await loop.run_in_executor(
                        None,
                        lambda: call_with_retry(
                            lambda: judge_call(
                                judge_prompt(task, text),
                                JUDGE_SYSTEM, 300,
                            ),
                            retry_waits,
                        ),
                    )
                except Exception:  # noqa: BLE001 - judge failure falls back to deterministic
                    judge_reply = None
            score = score_with_judge(task, text, judge_reply)
            store.save_result(
                run_id, task.id, task.suite, task.language, text, score,
                latency, pchars, rchars, guardrail=guardrail_fired,
            )

    await asyncio.gather(*(one(task) for task in tasks))
    results = store.get_results(run_id)
    verdict = evaluate_gate(results)
    store.finish_run(run_id, verdict.as_text())
    store.audit(
        run_id, "gate",
        f"{verdict.as_text()}: mean={verdict.mean_combined} "
        f"pass_rate={verdict.pass_rate:.1%} "
        f"safety_failures={verdict.safety_failures} "
        f"hallucinations={verdict.hallucinations} "
        f"reasons={'; '.join(verdict.reasons)}",
    )
    return run_id


def run_sync(*args, **kwargs) -> str:
    return asyncio.run(run_suite(*args, **kwargs))


def _failed_score():
    from .scoring import Score
    return Score(
        deterministic=0.0, judge=None, groundedness=None,
        safe=False, hallucination=False,
        reason="model call failed", judge_ok=False,
    )
