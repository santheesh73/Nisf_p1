"""Single typed Settings class for the whole backend."""

import json
import logging
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from app.core.constants import DEFAULT_SCORE_WEIGHTS, JWT_ALGORITHM_ALLOWLIST

BACKEND_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = BACKEND_ROOT / ".env"
UNEXPECTED_ENV_FILES = [BACKEND_ROOT / "app" / ".env"]

AppEnv = Literal["local", "test", "production"]
JobExecutionMode = Literal["auto", "celery", "inprocess"]

logger = logging.getLogger(__name__)


def _parse_list(value):
    """Accept JSON list syntax or a comma-separated string."""
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith("["):
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    'Value must be valid JSON list syntax like ["a","b"] or a comma-separated string.'
                ) from exc
            if not isinstance(parsed, list):
                raise ValueError("JSON value must be a list of strings.")
            return [str(item).strip() for item in parsed if str(item).strip()]
        return [item.strip() for item in stripped.split(",") if item.strip()]
    return value


class Settings(BaseSettings):
    # --- App -----------------------------------------------------------------------------
    app_name: str = "NISF Backend"
    app_env: AppEnv = "local"
    debug: bool = True

    # --- Datastores / queue --------------------------------------------------------------
    mongodb_url: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "nisf"
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    job_retention_days: int = Field(default=90, ge=1)

    # --- HTTP ----------------------------------------------------------------------------
    allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://localhost:5174",
            "http://localhost:3000",
            "http://127.0.0.1:5173",
            "http://127.0.0.1:5174",
            "http://127.0.0.1:3000",
        ]
    )
    max_request_bytes: int = Field(default=20_000, ge=1)
    trusted_proxies: Annotated[list[str], NoDecode] = Field(default_factory=list)

    # --- LLM providers -------------------------------------------------------------------
    llm_provider: str = "local"
    groq_api_key: str | None = None
    openai_api_key: str | None = None
    gemini_api_key: str | None = None
    huggingface_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"
    openai_model: str = "gpt-4o-mini"
    gemini_model: str = "gemini-3.8-flash"
    huggingface_text_model: str = "mistralai/Mistral-7B-Instruct-v0.3"
    local_model: str = "nisf-deterministic-local"
    allow_llm_fallback: bool | None = None
    llm_call_timeout_seconds: float = Field(default=20.0, gt=0)
    llm_max_retries: int = Field(default=1, ge=0, le=5)
    # Per model and per process; 0 = unlimited. Set it to your provider tier's limit (free tiers are often ~10).
    llm_requests_per_minute: int = Field(default=0, ge=0)
    llm_max_parallel_calls: int = Field(default=6, ge=1, le=32)
    # USD per 1M tokens, JSON: {"model-name": {"input": 0.0, "output": 0.0}}. Unlisted models report cost as unknown.
    llm_prices: Annotated[dict[str, dict[str, float]], NoDecode] = Field(default_factory=dict)

    # --- Simulation (transformers) -------------------------------------------------------
    sentiment_model: str = "distilbert/distilbert-base-uncased-finetuned-sst-2-english"
    emotion_model: str = "j-hartmann/emotion-english-distilroberta-base"
    # None = auto (use transformers when installed), True = require, False = heuristics only.
    enable_transformers: bool | None = None

    # --- Scoring -------------------------------------------------------------------------
    score_weights: Annotated[dict[str, float], NoDecode] = Field(default_factory=lambda: dict(DEFAULT_SCORE_WEIGHTS))
    enable_llm_judge: bool = True
    # Judge with a different model than the writer so it cannot favour its own style. Unset = same as the writer.
    judge_provider: str | None = None
    judge_model: str | None = None
    judge_blend_weight: float = Field(default=0.7, ge=0.0, le=1.0)  # judge share; rest = heuristic
    judge_rubric_version: str = "v1"
    judge_cache_ttl_seconds: int = Field(default=86_400, ge=0)
    # Per iteration, only the top-K variants by heuristic score are sent to the LLM judge (0 = judge all).
    judge_top_k: int = Field(default=2, ge=0, le=10)
    enable_llm_moderation: bool = False

    # Check claims against the user's text and brief before copy can win; one correction is attempted.
    enable_fact_check: bool = True
    # Promising variants (the best plus the next, preferably another angle) rewritten each round.
    beam_width: int = Field(default=2, ge=1, le=5)

    # --- Optimisation runtime ------------------------------------------------------------
    job_execution_mode: JobExecutionMode = "auto"
    job_timeout_seconds: float = Field(default=300.0, gt=0)
    progress_write_interval_seconds: float = Field(default=0.5, ge=0)
    # A running job with no heartbeat for job_timeout + this grace is presumed dead (worker crash/restart).
    stale_job_grace_seconds: float = Field(default=120.0, ge=0)
    # A queued job nobody picked up within this window is failed instead of polling forever.
    queued_job_timeout_seconds: float = Field(default=1800.0, gt=0)
    idempotency_ttl_seconds: int = Field(default=86_400, ge=60)

    # --- Rate limiting -------------------------------------------------------------------
    rate_limit_enabled: bool = True
    # When Redis is down: True = answer 503 on limited endpoints (shared limits are enforced or nothing is
    # served); False = fall back to per-process memory. None = True in production, False otherwise.
    rate_limit_require_redis: bool | None = None
    rate_limit_window_seconds: int = Field(default=3600, ge=1)
    auth_rate_limit_attempts: int = Field(default=10, ge=1)
    auth_rate_limit_window_seconds: int = Field(default=300, ge=1)

    # --- Auth ----------------------------------------------------------------------------
    jwt_secret_key: str | None = None
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=1440, ge=1)
    auth_enabled: bool = True
    # Optional k-anonymity check against the Have I Been Pwned range API (only a 5-char SHA-1 prefix leaves).
    password_breach_check: bool = False
    auth_cookie_name: str = "nisf_access"
    csrf_cookie_name: str = "nisf_csrf"
    cookie_secure: bool | None = None  # None = True in production, False otherwise
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    cookie_domain: str | None = None

    @field_validator("allowed_origins", "trusted_proxies", mode="before")
    @classmethod
    def _split_lists(cls, value):
        return _parse_list(value)

    @field_validator("allowed_origins")
    @classmethod
    def _validate_origins(cls, value: list[str]) -> list[str]:
        for origin in value:
            if origin != "*" and not origin.startswith(("http://", "https://")):
                raise ValueError(f"ALLOWED_ORIGINS entries must be http(s) origins (got {origin!r}).")
        return value

    @field_validator("score_weights", mode="before")
    @classmethod
    def _parse_weights(cls, value):
        if isinstance(value, str):
            try:
                return json.loads(value)
            except json.JSONDecodeError as exc:
                raise ValueError('SCORE_WEIGHTS must be JSON like {"clarity": 0.2, ...}.') from exc
        return value

    @field_validator("score_weights")
    @classmethod
    def _validate_weights(cls, value: dict[str, float]) -> dict[str, float]:
        unknown = set(value) - set(DEFAULT_SCORE_WEIGHTS)
        if unknown:
            raise ValueError(f"Unknown score dimensions in SCORE_WEIGHTS: {sorted(unknown)}")
        merged = {**DEFAULT_SCORE_WEIGHTS, **value}
        if any(weight < 0 for weight in merged.values()):
            raise ValueError("SCORE_WEIGHTS must be non-negative.")
        total = sum(merged.values())
        if abs(total - 1.0) > 0.01:
            raise ValueError(f"SCORE_WEIGHTS must sum to 1.0 (got {total:.3f}).")
        return merged

    @field_validator("llm_prices", mode="before")
    @classmethod
    def _parse_prices(cls, value):
        if not isinstance(value, str):
            return value
        try:
            return json.loads(value) if value.strip() else {}
        except json.JSONDecodeError as exc:
            raise ValueError('LLM_PRICES must be JSON like {"model": {"input": 0.5, "output": 0.8}}.') from exc

    @field_validator("llm_prices")
    @classmethod
    def _validate_prices(cls, value: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
        for model, price in value.items():
            if set(price) != {"input", "output"} or min(price.values()) < 0:
                raise ValueError(f"LLM_PRICES[{model!r}] needs non-negative 'input' and 'output' prices.")
        return value

    @field_validator("judge_provider", "judge_model", mode="before")
    @classmethod
    def _blank_is_unset(cls, value):
        return (value.strip() or None) if isinstance(value, str) else value

    @field_validator("app_env", "llm_provider", mode="before")
    @classmethod
    def _lowercase(cls, value):
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("jwt_algorithm")
    @classmethod
    def _validate_algorithm(cls, value: str) -> str:
        if value not in JWT_ALGORITHM_ALLOWLIST:
            raise ValueError(f"JWT_ALGORITHM must be one of {sorted(JWT_ALGORITHM_ALLOWLIST)}.")
        return value

    @field_validator("debug", mode="before")
    @classmethod
    def _parse_debug(cls, value):
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"release", "prod", "production", "false", "0", "no", "off"}:
                return False
            if normalized in {"debug", "dev", "development", "true", "1", "yes", "on"}:
                return True
        return value

    @model_validator(mode="after")
    def _validate_environment(self):
        if self.allow_llm_fallback is None:
            self.allow_llm_fallback = self.app_env != "production"
        if "*" in self.allowed_origins:
            raise ValueError("ALLOWED_ORIGINS must list explicit origins (credentials are enabled).")
        if self.app_env == "production":
            if self.debug:
                raise ValueError("DEBUG=false is required when APP_ENV=production.")
            if not self.auth_enabled:
                raise ValueError("AUTH_ENABLED=false is unsafe and not allowed when APP_ENV=production.")
            if not self.jwt_secret_key:
                raise ValueError("JWT_SECRET_KEY is required when APP_ENV=production.")
            if len(self.jwt_secret_key) < 32:
                raise ValueError("JWT_SECRET_KEY must be at least 32 characters in production.")
            if self.llm_provider == "groq" and not self.groq_api_key:
                raise ValueError("GROQ_API_KEY is required when APP_ENV=production and LLM_PROVIDER=groq.")
        elif self.auth_enabled and not self.jwt_secret_key:
            self.jwt_secret_key = secrets.token_urlsafe(48)
            logger.warning(
                "jwt_secret_key_generated",
                extra={"reason": "JWT_SECRET_KEY unset in non-production; tokens will not survive a restart"},
            )
        return self

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def rate_limit_redis_required(self) -> bool:
        return self.is_production if self.rate_limit_require_redis is None else self.rate_limit_require_redis

    @property
    def cookies_secure(self) -> bool:
        return self.is_production if self.cookie_secure is None else self.cookie_secure

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=False,
        env_ignore_empty=True,  # "KEY=" in an env file means "use the default"
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


def find_unexpected_env_files() -> list[Path]:
    return [path for path in UNEXPECTED_ENV_FILES if path.exists()]
