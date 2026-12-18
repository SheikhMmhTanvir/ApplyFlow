"""Centralized, environment-based configuration.

All values come from environment variables (or a local ``.env`` file). Nothing
secret is hardcoded; ``AI_API_KEY`` and ``SMTP_PASSWORD`` are held as
``SecretStr`` so they never appear in logs or reprs.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "ApplyFlow"
    APP_ENV: Literal["development", "test", "production"] = "development"
    LOG_LEVEL: str = "INFO"
    LOG_JSON: bool = True

    DATABASE_URL: str = "sqlite:///./applyflow.db"
    AUTO_MIGRATE: bool = True

    # AI provider: mock (default, offline), groq, openai (any OpenAI-compatible endpoint), none
    AI_PROVIDER: Literal["mock", "groq", "openai", "none"] = "mock"
    AI_API_KEY: SecretStr = SecretStr("")
    AI_MODEL: str = ""
    AI_BASE_URL: str = ""
    AI_TIMEOUT_SECONDS: float = 30.0
    AI_MAX_TOKENS: int = 900

    STORAGE_DIR: Path = Path("./storage")
    MAX_RESUME_SIZE_MB: int = 10
    MAX_REQUEST_SIZE_MB: int = 12

    JOB_SYNC_INTERVAL_HOURS: float = 6
    REMINDER_CHECK_INTERVAL_MINUTES: int = 15
    SCHEDULER_ENABLED: bool = True
    DEMO_MODE: bool = True

    HTTP_TIMEOUT_SECONDS: float = 20.0
    HTTP_MAX_RETRIES: int = 3
    HTTP_USER_AGENT: str = "ApplyFlow/1.0 (personal job search assistant)"

    ENABLE_BROWSER_AUTOMATION: bool = False
    ENABLE_AUTO_SUBMISSION: bool = False
    BROWSER_HEADLESS: bool = True
    BROWSER_EXECUTABLE_PATH: str = ""
    BROWSER_REVIEW_TIMEOUT_SECONDS: int = 600
    AUTOMATION_ALLOWED_DOMAINS: str = "boards.greenhouse.io,job-boards.greenhouse.io,jobs.lever.co,jobs.ashbyhq.com"

    FRONTEND_URL: str = "http://localhost:5173"
    CORS_EXTRA_ORIGINS: str = ""
    RATE_LIMIT_PER_MINUTE: int = 240
    # How many reverse proxies sit in front of the API and append to X-Forwarded-For.
    # Rate limits use the address that many entries from the right, which a client cannot fake.
    # 1: docker-compose (nginx) or Render alone. 2: Vercel rewrite in front of Render. 0: no proxy.
    TRUSTED_PROXY_HOPS: int = 1

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: SecretStr = SecretStr("")
    SMTP_FROM: str = ""

    # ------------------------------------------------------------------ accounts (multi-user)
    # Email delivery for verification / password reset / reminders.
    # console: log the link (development); resend / brevo / gmail_script: HTTPS (works on Render free, which
    # blocks SMTP ports); smtp: any SMTP server (paid hosts only).
    EMAIL_PROVIDER: Literal["console", "resend", "brevo", "gmail_script", "smtp", "none"] = "console"
    EMAIL_API_KEY: SecretStr = SecretStr("")  # gmail_script: the shared secret saved in the script
    EMAIL_SCRIPT_URL: str = ""  # gmail_script: the Apps Script web app URL (ends in /exec)
    EMAIL_FROM: str = ""  # e.g. "ApplyFlow <no-reply@yourdomain.com>"
    # Unverified accounts can sign in and browse, but AI features stay locked until the email is verified.
    REQUIRE_VERIFIED_EMAIL_FOR_AI: bool = True
    # New and existing accounts must confirm their email before they can sign in. Only enforced when a real
    # email provider is set up (not "console" / "none"), so local development is not locked out. Admins
    # (ADMIN_EMAILS) are never blocked.
    REQUIRE_VERIFIED_EMAIL_TO_SIGN_IN: bool = True
    # Minimum wait between two confirmation emails to the same account (protects the free daily email quota).
    VERIFY_RESEND_COOLDOWN_SECONDS: int = 120
    ALLOW_SIGNUPS: bool = True
    # Comma-separated emails that become admins when they sign up (or on next start if they already exist).
    ADMIN_EMAILS: str = ""
    SESSION_DAYS: int = 30
    SESSION_COOKIE_NAME: str = "applyflow_session"
    # lax: frontend and API on the same site (Vercel rewrite, docker-compose). none: different sites (needs HTTPS).
    SESSION_COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    SESSION_COOKIE_SECURE: bool | None = None  # default: true in production
    AUTH_RATE_LIMIT_PER_MINUTE: int = 10
    VERIFY_TOKEN_HOURS: int = 48
    RESET_TOKEN_MINUTES: int = 60

    # Per-user daily AI call limit (admins can override per user). 0 = unlimited.
    AI_DAILY_LIMIT_PER_USER: int = 20

    # Shared secret for /api/v1/cron/* (call from cron-job.org because free hosts sleep).
    CRON_SECRET: SecretStr = SecretStr("")

    # File storage: local disk (default) or any S3-compatible bucket (Cloudflare R2, Backblaze B2, AWS S3, MinIO).
    STORAGE_BACKEND: Literal["local", "s3"] = "local"
    S3_BUCKET: str = ""
    S3_ENDPOINT_URL: str = ""  # R2: https://<account_id>.r2.cloudflarestorage.com
    S3_REGION: str = "auto"
    S3_ACCESS_KEY_ID: str = ""
    S3_SECRET_ACCESS_KEY: SecretStr = SecretStr("")
    S3_PREFIX: str = "applyflow/"

    # Shown on the privacy / terms pages.
    OPERATOR_NAME: str = "ApplyFlow"
    CONTACT_EMAIL: str = ""

    @field_validator("DATABASE_URL")
    @classmethod
    def _normalize_postgres(cls, v: str) -> str:
        # Neon / Heroku style URLs use postgres:// ; SQLAlchemy needs a driver name.
        if v.startswith("postgres://"):
            v = "postgresql+psycopg://" + v[len("postgres://") :]
        elif v.startswith("postgresql://"):
            v = "postgresql+psycopg://" + v[len("postgresql://") :]
        return v

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")

    @property
    def admin_emails(self) -> set[str]:
        return {e.strip().lower() for e in self.ADMIN_EMAILS.split(",") if e.strip()}

    @property
    def frontend_is_local(self) -> bool:
        from urllib.parse import urlparse

        host = (urlparse(self.FRONTEND_URL).hostname or "").lower()
        return host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".localhost")

    @property
    def dev_conveniences(self) -> bool:
        """Development shortcuts (public /docs, first sign-up becomes admin) only on a local machine.

        A copied development .env on a public server must not hand admin rights to the first
        stranger who signs up or publish the API schema.
        """
        return self.APP_ENV != "production" and self.frontend_is_local

    @property
    def cookie_secure(self) -> bool:
        if self.SESSION_COOKIE_SECURE is not None:
            return self.SESSION_COOKIE_SECURE
        return self.APP_ENV == "production" or self.SESSION_COOKIE_SAMESITE == "none"

    @property
    def max_resume_bytes(self) -> int:
        return self.MAX_RESUME_SIZE_MB * 1024 * 1024

    @property
    def cors_origins(self) -> list[str]:
        origins = [self.FRONTEND_URL.rstrip("/")]
        origins += [o.strip().rstrip("/") for o in self.CORS_EXTRA_ORIGINS.split(",") if o.strip()]
        return origins

    @property
    def allowed_automation_domains(self) -> list[str]:
        return [d.strip().lower() for d in self.AUTOMATION_ALLOWED_DOMAINS.split(",") if d.strip()]

    @property
    def resume_dir(self) -> Path:
        return self.STORAGE_DIR / "resumes"

    @property
    def documents_dir(self) -> Path:
        return self.STORAGE_DIR / "documents"

    @property
    def evidence_dir(self) -> Path:
        return self.STORAGE_DIR / "evidence"

    def ensure_storage(self) -> None:
        for d in (self.resume_dir, self.documents_dir, self.evidence_dir):
            d.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()


ScoringWeights = dict[str, float]
DEFAULT_WEIGHTS: ScoringWeights = {"skills": 45.0, "title": 25.0, "location": 15.0, "experience": 15.0}
DEFAULT_MATCH_THRESHOLD = 60.0
# Per-user settings (stored in ``user_settings``).
SETTINGS_DEFAULTS: dict[str, object] = {
    "match_weights": DEFAULT_WEIGHTS,
    "match_threshold": DEFAULT_MATCH_THRESHOLD,
    "automation_level": 1,
    "auto_save_threshold": 70.0,
    "email_notifications": False,
}
