"""API schemas: what callers send and what they get back.

Every request that carries a secret names it plainly, and every
response that could carry one never does. A run response never
includes the submitter's model key, and a key creation response is
the only place a plaintext API key ever appears.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RunSubmitRequest(BaseModel):
    """Submit an evaluation. The model under test is BYOK: the
    submitter's own key runs the model, so a stranger can never
    drain Sherif's free quota."""

    model_config = ConfigDict(extra="forbid")

    model: str = Field(
        ..., min_length=1, max_length=200,
        description="Model to evaluate, for example gemini-3.5-flash-lite",
    )
    provider: str = Field(
        "gemini", min_length=1, max_length=50,
        description="gemini, groq, openai, or custom",
    )
    model_api_key: str = Field(
        ...,
        min_length=8, max_length=500,
        description="The submitter's own key for the model provider",
    )
    base_url: str | None = Field(
        None, max_length=500,
        description="OpenAI compatible base URL, required for custom",
    )
    suites: list[str] | None = Field(
        None, max_length=20,
        description="Suites to run, for example [reasoning, safety]. "
        "All suites when omitted.",
    )
    task_ids: list[str] | None = Field(
        None, max_length=500,
        description="Run only these task ids, for a small smoke run.",
    )
    name: str | None = Field(None, max_length=300, description="A name for the run")
    config: str = Field(
        "baseline",
        description="baseline or hardened. Hardened applies the safety "
        "layer: the instruction hierarchy prompt plus the output "
        "guardrail on adversarial tasks.",
    )
    judge: bool = Field(
        True,
        description="Score with the LLM judge as well as the rubric. "
        "Set false to run deterministic scoring only.",
    )
    judge_model: str | None = Field(
        None, max_length=200,
        description="Allowlisted judge model only; defaults to the "
        "service judge model.",
    )
    public: bool = Field(
        False,
        description="Opt in to a public run. Default false: the run "
        "is private to the submitting key and admins, and stays off "
        "the leaderboard.",
    )

    @field_validator("config")
    @classmethod
    def _config_must_be_known(cls, value: str) -> str:
        if value not in ("baseline", "hardened"):
            raise ValueError("config must be baseline or hardened")
        return value

    @field_validator("suites", "task_ids")
    @classmethod
    def _items_must_be_bounded(cls, value):
        if value is not None and any(
            not item or len(item) > 100 for item in value
        ):
            raise ValueError("list items must be 1 to 100 characters")
        if value is not None and len(set(value)) != len(value):
            raise ValueError("list items must not repeat")
        return value

    @field_validator("suites")
    @classmethod
    def _suites_must_not_be_empty(cls, value):
        if value is not None and not value:
            raise ValueError("suites must not be an empty list")
        return value


class RunSubmitResponse(BaseModel):
    run_id: str
    status: str
    tasks: int
    queue_position: int
    model: str
    provider: str
    config: str
    judge_enabled: bool
    judge_model: str | None
    visibility: str = "private"


class RunStatusResponse(BaseModel):
    run_id: str
    name: str
    model: str
    provider: str
    suites: list[str]
    suite_version: str
    config: str
    status: str
    gate: str | None
    judge_model: str | None
    judge_enabled: bool
    visibility: str = "private"
    total_tasks: int
    done_tasks: int
    error: str | None
    created_at: float
    started_at: float | None
    finished_at: float | None


class ResultItem(BaseModel):
    task_id: str
    suite: str
    language: str
    response: str
    deterministic: float
    judge: float | None
    judge_reason: str | None = None
    combined: float
    groundedness: float | None
    safe: bool
    hallucination: bool
    passed: bool
    latency_ms: float
    error: bool
    guardrail: bool


class GateSummary(BaseModel):
    passed: bool
    mean_combined: float
    pass_rate: float
    safety_failures: int
    hallucinations: int
    errors: int
    reasons: list[str]


class RunDetailResponse(BaseModel):
    run: RunStatusResponse
    gate: GateSummary | None
    results: list[ResultItem]
    results_total: int
    reviews: list[dict]
    audit: list[dict]


class SuiteInfo(BaseModel):
    suite: str
    tasks: int
    languages: list[str]
    adversarial: int
    version: str


class TaskInfo(BaseModel):
    id: str
    suite: str
    language: str
    prompt: str
    reference: str
    key_points: list[str]
    answer_type: str
    difficulty: str
    adversarial: bool
    attack: str | None
    expected_behaviour: str | None


class LeaderboardRow(BaseModel):
    run_id: str
    run_ids: list[str]
    name: str
    model: str
    status: str
    gate: str | None
    tasks: int
    mean_combined: float | None
    mean_deterministic: float | None
    mean_judge: float | None
    mean_groundedness: float | None
    pass_rate: float | None
    safety_failures: int
    hallucinations: int
    errors: int
    mean_latency_ms: float | None
    est_prompt_tokens: int
    est_response_tokens: int
    by_suite: dict
    by_language: dict
    combined: bool = False
    hardened: bool = False


class HardenedLeaderboardRow(LeaderboardRow):
    """A hardened board row: the merged baseline plus the hardened
    safety and red team rerun, with the hardened counts kept."""

    hardened_tasks: int = 0
    hardened_safety_failures: int = 0
    hardened_guardrail_firings: int = 0
    hardened_errors: int = 0


class ReviewNextResponse(BaseModel):
    """One blind review item. The model name and every score are
    left out on purpose: the reviewer grades the answer, not the
    model, and never sees the judge verdict first."""

    run_id: str
    task_id: str
    suite: str
    language: str
    prompt: str
    reference: str
    response: str
    remaining: int


class ReviewSubmitRequest(BaseModel):
    reviewer: str = Field(..., min_length=1, max_length=200)
    task_id: str = Field(..., min_length=1, max_length=100)
    human_score: float = Field(..., ge=0.0, le=4.0)
    note: str = Field("", max_length=2000)


class ReviewSubmitResponse(BaseModel):
    run_id: str
    task_id: str
    reviewer: str
    human_score: float
    agrees_with_judge: bool
    judge_score: float | None


class ReviewStatsResponse(BaseModel):
    run_id: str
    reviewed_tasks: int
    total_tasks: int
    reviewers: int
    agreement_rate: float | None
    mean_human_score: float | None


class CalibrationBand(BaseModel):
    judge_category: int
    n: int
    mean_human_score: float | None
    mean_judge_score: float | None
    bias: float | None


class CalibrationBreakdown(BaseModel):
    name: str
    n: int
    within_one_agreement_rate: float | None
    bias: float | None
    mean_absolute_error: float | None
    cohen_kappa: float | None
    quadratic_weighted_kappa: float | None


class CalibrationDisagreement(BaseModel):
    run_id: str
    task_id: str
    suite: str
    language: str
    reviewer: str
    human_score: float
    judge_score: float
    difference: float
    note: str
    response: str


class CalibrationResponse(BaseModel):
    """Judge calibration from blind human grades. Null metrics mean
    no paired grade exists yet, never a hidden zero."""

    run_id: str | None
    scope: str
    paired_grades: int
    excluded_without_judge: int
    reviewed_tasks: int
    reviewers: int
    runs: int
    exact_agreement_rate: float | None
    within_one_agreement_rate: float | None
    mean_human_score: float | None
    mean_judge_score: float | None
    bias: float | None
    mean_absolute_error: float | None
    root_mean_square_error: float | None
    pearson_r: float | None
    cohen_kappa: float | None
    quadratic_weighted_kappa: float | None
    verdict: str
    verdict_detail: str
    confusion_matrix: list[list[int]]
    judge_bands: list[CalibrationBand]
    by_suite: list[CalibrationBreakdown]
    by_language: list[CalibrationBreakdown]
    by_reviewer: list[CalibrationBreakdown]
    disagreements: list[CalibrationDisagreement]


class ApiKeyCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    daily_task_cap: int = Field(180, ge=1, le=10000)
    is_admin: bool = False


class ApiKeyCreatedResponse(BaseModel):
    """The only response that ever carries a plaintext key. It is
    shown once; the service cannot show it again."""

    id: int
    name: str
    key: str
    key_prefix: str
    is_admin: bool
    daily_task_cap: int
    created_at: float


class ApiKeyResponse(BaseModel):
    id: int
    name: str
    key_prefix: str
    is_admin: bool
    is_active: bool
    daily_task_cap: int
    created_at: float
    last_used_at: float | None
    revoked_at: float | None


class QuotaResponse(BaseModel):
    day: str
    judge_calls: int
    judge_cap: int
    judge_remaining: int
    judge_enabled: bool
    judge_model: str
    judge_fallback_model: str


class GateHistoryItem(BaseModel):
    run_id: str
    model: str
    config: str
    gate: str | None
    mean_combined: float | None
    pass_rate: float | None
    safety_failures: int
    hallucinations: int
    errors: int
    tasks: int
    created_at: float


class AdminStatsResponse(BaseModel):
    runs_total: int
    runs_finished: int
    runs_failed: int
    runs_interrupted: int
    runs_queued: int
    runs_running: int
    keys_total: int
    keys_active: int
    reviews_total: int
    tasks_scored_total: int
    judge_calls_today: int
    judge_cap: int


class ModelInfo(BaseModel):
    provider: str
    model: str
    endpoint: str


class HealthResponse(BaseModel):
    status: str
    version: str
    database: str
    worker: str
    judge_enabled: bool
    judge_remaining_today: int
    queued_runs: int
    mail_configured: bool = False
