"""Configuration: every setting comes from the environment, with a
free tier default. No secret is ever given a default value; a missing
key means that feature is off until the operator sets it.

Settings are read once at import time into a plain object, so tests
can build a fresh Settings from a dict of overrides.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _float_env(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def _bool_env(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _public_base_url() -> str:
    """Origin used in emailed account links.

    An explicit PUBLIC_BASE_URL wins, except a localhost value on a
    hosted deployment: render.yaml declares the production origin,
    but a service created before that declaration, or never synced
    from the blueprint, has no such variable and would otherwise
    email links to http://localhost:8000, which cannot load on the
    recipient phone. Render injects RENDER_EXTERNAL_URL at runtime,
    so use it whenever the explicit value is missing, blank or
    loopback. Local development keeps the localhost default.
    """
    explicit = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    hosted = os.environ.get("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
    loopback = explicit.startswith(
        ("http://localhost", "https://localhost",
         "http://127.0.0.1", "https://127.0.0.1"))
    if explicit and not (hosted and loopback):
        return explicit
    return hosted or explicit or "http://localhost:8000"


@dataclass
class Settings:
    """All service settings, from the environment unless overridden."""

    database_url: str = field(
        default_factory=lambda: os.environ.get(
            "DATABASE_URL", "sqlite:///./evalforgeservice.db"
        )
    )
    tasks_dir: str = field(
        default_factory=lambda: os.environ.get("EVALFORGE_TASKS_DIR", "")
    )
    admin_api_key: str = field(
        default_factory=lambda: os.environ.get("ADMIN_API_KEY", "")
    )
    service_encryption_key: str = field(
        default_factory=lambda: os.environ.get("SERVICE_ENCRYPTION_KEY", "")
    )
    gemini_api_key: str = field(
        default_factory=lambda: os.environ.get("GEMINI_API_KEY", "")
    )
    groq_api_key: str = field(
        default_factory=lambda: os.environ.get("GROQ_API_KEY", "")
    )
    judge_model: str = field(
        default_factory=lambda: os.environ.get(
            "JUDGE_MODEL", "gemini-3.5-flash-lite"
        )
    )
    judge_fallback_model: str = field(
        default_factory=lambda: os.environ.get(
            "JUDGE_FALLBACK_MODEL", "openai/gpt-oss-120b"
        )
    )
    judge_daily_cap: int = field(
        default_factory=lambda: _int_env("JUDGE_DAILY_CAP", 400)
    )
    default_key_daily_task_cap: int = field(
        default_factory=lambda: _int_env("DEFAULT_KEY_DAILY_TASK_CAP", 180)
    )
    max_tasks_per_run: int = field(
        default_factory=lambda: _int_env("MAX_TASKS_PER_RUN", 180)
    )
    run_concurrency: int = field(
        default_factory=lambda: _int_env("RUN_CONCURRENCY", 4)
    )
    worker_poll_seconds: float = field(
        default_factory=lambda: _float_env("WORKER_POLL_SECONDS", 2.0)
    )
    worker_enabled: bool = field(
        default_factory=lambda: _bool_env("WORKER_ENABLED", True)
    )
    worker_lease_seconds: float = field(
        default_factory=lambda: _float_env("WORKER_LEASE_SECONDS", 300.0)
    )
    submissions_per_minute: int = field(
        default_factory=lambda: _int_env("SUBMISSIONS_PER_MINUTE", 10)
    )
    worker_name: str = field(
        default_factory=lambda: os.environ.get("WORKER_NAME", "inprocess")
    )
    public_base_url: str = field(default_factory=_public_base_url)
    smtp_host: str = field(default_factory=lambda: os.environ.get("SMTP_HOST", ""))
    smtp_port: int = field(default_factory=lambda: _int_env("SMTP_PORT", 587))
    smtp_username: str = field(default_factory=lambda: os.environ.get("SMTP_USERNAME", ""))
    smtp_password: str = field(default_factory=lambda: os.environ.get("SMTP_PASSWORD", ""))
    smtp_from: str = field(default_factory=lambda: os.environ.get("SMTP_FROM", ""))
    smtp_starttls: bool = field(default_factory=lambda: _bool_env("SMTP_STARTTLS", True))
    brevo_api_key: str = field(default_factory=lambda: os.environ.get("BREVO_API_KEY", ""))
    mailjet_api_key: str = field(default_factory=lambda: os.environ.get("MAILJET_API_KEY", ""))
    mailjet_secret_key: str = field(default_factory=lambda: os.environ.get("MAILJET_SECRET_KEY", ""))
    mail_from: str = field(default_factory=lambda: os.environ.get("MAIL_FROM", ""))
    mail_from_name: str = field(default_factory=lambda: os.environ.get("MAIL_FROM_NAME", "EvalForge"))
    mail_reply_to: str = field(default_factory=lambda: os.environ.get("MAIL_REPLY_TO", ""))
    log_level: str = field(default_factory=lambda: os.environ.get("LOG_LEVEL", "INFO"))
    pdf_font_path: str = field(default_factory=lambda: os.environ.get("EVALFORGE_PDF_FONT", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
    webhook_timeout_seconds: float = field(default_factory=lambda: _float_env("WEBHOOK_TIMEOUT_SECONDS", 10.0))

    def __post_init__(self) -> None:
        # Operator dashboards invite paste whitespace around keys and
        # sender values. A single stray space or newline turns a valid
        # Mailjet or Brevo credential into a provider 401, so mail
        # settings are stripped once here, for env values and for
        # direct overrides alike. Whitespace only values become empty
        # and therefore honestly unconfigured.
        if isinstance(self.public_base_url, str):
            self.public_base_url = self.public_base_url.strip().rstrip("/")
        for name in (
            "smtp_host",
            "smtp_username",
            "smtp_password",
            "smtp_from",
            "brevo_api_key",
            "mailjet_api_key",
            "mailjet_secret_key",
            "mail_from",
            "mail_from_name",
            "mail_reply_to",
        ):
            value = getattr(self, name)
            if isinstance(value, str):
                setattr(self, name, value.strip())

    def mail_from_address(self) -> str:
        return (self.mail_from or self.smtp_from).strip()

    def mail_provider(self) -> str:
        if self.mailjet_api_key and self.mailjet_secret_key and self.mail_from_address():
            return "mailjet"
        if self.brevo_api_key and self.mail_from_address():
            return "brevo"
        if self.smtp_host and self.mail_from_address():
            return "smtp"
        return "none"

    def mail_enabled(self) -> bool:
        return self.mail_provider() != "none"

    def judge_enabled(self) -> bool:
        """True when at least one judge key is available."""
        return bool(self.gemini_api_key or self.groq_api_key)


settings = Settings()
