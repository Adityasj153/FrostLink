"""Environment-aware configuration management for FrostLink.

Supports three explicit runtime profiles:
- DEVELOPMENT: local defaults, optional LocalStack, relaxed secret checks.
- TESTING: isolated in-memory/test database, external calls disabled/mocked.
- PRODUCTION: strict validation, requires explicit PostgreSQL URL and secret key.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from enum import Enum
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env", override=False)


class AppEnv(str, Enum):
    DEVELOPMENT = "DEVELOPMENT"
    TESTING = "TESTING"
    PRODUCTION = "PRODUCTION"


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _as_int(value: str | None, default: int) -> int:
    if value is None or value.strip() == "":
        return default
    return int(value.strip())


def _as_float(value: str | None, default: float) -> float:
    if value is None or value.strip() == "":
        return default
    return float(value.strip())


@dataclass(frozen=True)
class PriorityWeights:
    """Configurable weights and caps for the emergency priority scoring engine."""

    severity_max_points: float = 35.0
    people_max_points: float = 20.0
    people_cap_count: int = 10
    vulnerable_points: float = 20.0
    waiting_max_points: float = 15.0
    waiting_cap_minutes: float = 120.0
    no_shelter_points: float = 10.0
    critical_override_severity: int = 5
    critical_override_min_score: int = 90


@dataclass(frozen=True)
class Settings:
    """Centralised runtime configuration loaded from environment variables."""

    app_env: AppEnv = AppEnv.DEVELOPMENT
    log_level: str = "INFO"
    log_format: str = "json"

    # Database
    database_url: str = "sqlite:///./frostlink_dev.db"
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_echo: bool = False

    # Security & sessions
    auth_secret_key: str = "dev-only-insecure-secret-change-in-production"
    session_ttl_minutes: int = 480
    max_login_attempts: int = 5
    login_window_seconds: int = 300
    rate_limit_requests_per_minute: int = 60

    # OpenWeather
    openweather_api_key: str = ""
    openweather_base_url: str = "https://api.openweathermap.org/data/2.5/weather"
    weather_cache_ttl_seconds: int = 600

    # Twilio
    twilio_enabled: bool = False
    twilio_account_sid: str = ""
    twilio_api_key: str = ""
    twilio_api_secret: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""
    admin_alert_phone: str = ""

    # Telegram Bot API (zero-cost alert channel, no carrier/DLT restrictions)
    telegram_enabled: bool = False
    telegram_bot_token: str = ""
    telegram_admin_chat_id: str = ""
    telegram_volunteer_chat_id: str = ""
    telegram_api_base_url: str = "https://api.telegram.org"

    # Email / SMTP (universal alert channel via Python stdlib smtplib)
    email_enabled: bool = False
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_use_tls: bool = True
    smtp_username: str = ""
    smtp_password: str = ""
    email_from_address: str = ""
    admin_alert_email: str = ""

    # AWS
    aws_region: str = "ap-south-1"
    aws_endpoint_url: str | None = None
    aws_s3_bucket: str = "frostlink-emergency-media-dev"
    aws_s3_presigned_ttl_seconds: int = 900
    aws_s3_max_upload_mb: int = 5

    # CloudWatch
    cloudwatch_enabled: bool = False
    cloudwatch_log_group: str = "/frostlink/backend"
    cloudwatch_namespace: str = "FrostLink/EmergencyOps"

    # ML & Inventory thresholds
    cold_risk_model_path: str = "ml/models/cold_risk_model.joblib"
    shortage_thresholds: dict[str, int] = field(
        default_factory=lambda: {
            "BLANKETS": 15,
            "FOOD": 25,
            "CLOTHING": 15,
            "MEDICAL_SUPPLIES": 10,
        }
    )

    # Optional integrations
    strands_agent_enabled: bool = False
    opensearch_enabled: bool = False
    opensearch_endpoint: str = ""
    opensearch_index: str = "frostlink-emergencies"

    # Priority engine weights
    priority_weights: PriorityWeights = field(default_factory=PriorityWeights)

    @property
    def is_production(self) -> bool:
        return self.app_env == AppEnv.PRODUCTION

    @property
    def is_testing(self) -> bool:
        return self.app_env == AppEnv.TESTING

    @property
    def is_development(self) -> bool:
        return self.app_env == AppEnv.DEVELOPMENT

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def resolved_model_path(self) -> Path:
        p = Path(self.cold_risk_model_path)
        return p if p.is_absolute() else PROJECT_ROOT / p

    def validate(self) -> None:
        """Validate critical invariants for the active environment profile."""
        if self.is_production:
            if self.is_sqlite or "localhost" in self.database_url or "127.0.0.1" in self.database_url:
                raise ValueError(
                    "PRODUCTION profile requires a managed PostgreSQL DATABASE_URL "
                    "(not SQLite or localhost)."
                )
            if (
                not self.auth_secret_key
                or "dev-only" in self.auth_secret_key
                or len(self.auth_secret_key) < 32
            ):
                raise ValueError(
                    "PRODUCTION profile requires a strong AUTH_SECRET_KEY (>= 32 chars)."
                )
            if self.aws_endpoint_url:
                raise ValueError(
                    "PRODUCTION profile must not use a custom LocalStack AWS_ENDPOINT_URL."
                )

        if self.aws_s3_max_upload_mb <= 0 or self.aws_s3_max_upload_mb > 50:
            raise ValueError("AWS_S3_MAX_UPLOAD_MB must be between 1 and 50.")

        if self.weather_cache_ttl_seconds < 0:
            raise ValueError("WEATHER_CACHE_TTL_SECONDS must be non-negative.")


def load_settings(env_override: dict[str, str] | None = None) -> Settings:
    """Build a Settings instance from process env (and optional overrides)."""
    env = dict(os.environ)
    if env_override:
        env.update(env_override)

    raw_app_env = (env.get("APP_ENV") or "DEVELOPMENT").strip().upper()
    try:
        app_env = AppEnv(raw_app_env)
    except ValueError as exc:
        raise ValueError(
            f"Invalid APP_ENV '{raw_app_env}'. Must be one of: DEVELOPMENT, TESTING, PRODUCTION."
        ) from exc

    default_db = (
        "sqlite:///:memory:"
        if app_env == AppEnv.TESTING
        else "sqlite:///./frostlink_dev.db"
    )
    endpoint = (env.get("AWS_ENDPOINT_URL") or "").strip() or None

    settings = Settings(
        app_env=app_env,
        log_level=(env.get("LOG_LEVEL") or "INFO").strip().upper(),
        log_format=(env.get("LOG_FORMAT") or "json").strip().lower(),
        database_url=(env.get("DATABASE_URL") or default_db).strip(),
        db_pool_size=_as_int(env.get("DB_POOL_SIZE"), 5),
        db_max_overflow=_as_int(env.get("DB_MAX_OVERFLOW"), 10),
        db_echo=_as_bool(env.get("DB_ECHO"), False),
        auth_secret_key=(env.get("AUTH_SECRET_KEY") or "dev-only-insecure-secret-change-in-production").strip(),
        session_ttl_minutes=_as_int(env.get("SESSION_TTL_MINUTES"), 480),
        max_login_attempts=_as_int(env.get("MAX_LOGIN_ATTEMPTS"), 5),
        login_window_seconds=_as_int(env.get("LOGIN_WINDOW_SECONDS"), 300),
        rate_limit_requests_per_minute=_as_int(env.get("RATE_LIMIT_REQUESTS_PER_MINUTE"), 60),
        openweather_api_key=(env.get("OPENWEATHER_API_KEY") or "").strip(),
        openweather_base_url=(
            env.get("OPENWEATHER_BASE_URL") or "https://api.openweathermap.org/data/2.5/weather"
        ).strip(),
        weather_cache_ttl_seconds=_as_int(env.get("WEATHER_CACHE_TTL_SECONDS"), 600),
        twilio_enabled=_as_bool(env.get("TWILIO_ENABLED"), False),
        twilio_account_sid=(env.get("TWILIO_ACCOUNT_SID") or "").strip(),
        twilio_api_key=(env.get("TWILIO_API_KEY") or "").strip(),
        twilio_api_secret=(env.get("TWILIO_API_SECRET") or "").strip(),
        twilio_auth_token=(env.get("TWILIO_AUTH_TOKEN") or "").strip(),
        twilio_from_number=(env.get("TWILIO_FROM_NUMBER") or "").strip(),
        admin_alert_phone=(env.get("ADMIN_ALERT_PHONE") or "").strip(),
        telegram_enabled=_as_bool(env.get("TELEGRAM_ENABLED"), False),
        telegram_bot_token=(env.get("TELEGRAM_BOT_TOKEN") or "").strip(),
        telegram_admin_chat_id=(env.get("TELEGRAM_ADMIN_CHAT_ID") or "").strip(),
        telegram_volunteer_chat_id=(env.get("TELEGRAM_VOLUNTEER_CHAT_ID") or "").strip(),
        telegram_api_base_url=(
            env.get("TELEGRAM_API_BASE_URL") or "https://api.telegram.org"
        ).strip().rstrip("/"),
        email_enabled=_as_bool(env.get("EMAIL_ENABLED"), False),
        smtp_host=(env.get("SMTP_HOST") or "smtp.gmail.com").strip(),
        smtp_port=_as_int(env.get("SMTP_PORT"), 587),
        smtp_use_tls=_as_bool(env.get("SMTP_USE_TLS"), True),
        smtp_username=(env.get("SMTP_USERNAME") or "").strip(),
        smtp_password=(env.get("SMTP_PASSWORD") or "").strip(),
        email_from_address=(env.get("EMAIL_FROM_ADDRESS") or env.get("SMTP_USERNAME") or "").strip(),
        admin_alert_email=(env.get("ADMIN_ALERT_EMAIL") or "").strip(),
        aws_region=(env.get("AWS_REGION") or "ap-south-1").strip(),
        aws_endpoint_url=endpoint,
        aws_s3_bucket=(env.get("AWS_S3_BUCKET") or "frostlink-emergency-media-dev").strip(),
        aws_s3_presigned_ttl_seconds=_as_int(env.get("AWS_S3_PRESIGNED_TTL_SECONDS"), 900),
        aws_s3_max_upload_mb=_as_int(env.get("AWS_S3_MAX_UPLOAD_MB"), 5),
        cloudwatch_enabled=_as_bool(env.get("CLOUDWATCH_ENABLED"), False),
        cloudwatch_log_group=(env.get("CLOUDWATCH_LOG_GROUP") or "/frostlink/backend").strip(),
        cloudwatch_namespace=(env.get("CLOUDWATCH_NAMESPACE") or "FrostLink/EmergencyOps").strip(),
        cold_risk_model_path=(
            env.get("COLD_RISK_MODEL_PATH") or "ml/models/cold_risk_model.joblib"
        ).strip(),
        shortage_thresholds={
            "BLANKETS": _as_int(env.get("SHORTAGE_THRESHOLD_BLANKETS"), 15),
            "FOOD": _as_int(env.get("SHORTAGE_THRESHOLD_FOOD"), 25),
            "CLOTHING": _as_int(env.get("SHORTAGE_THRESHOLD_CLOTHING"), 15),
            "MEDICAL_SUPPLIES": _as_int(env.get("SHORTAGE_THRESHOLD_MEDICAL_SUPPLIES"), 10),
        },
        strands_agent_enabled=_as_bool(env.get("STRANDS_AGENT_ENABLED"), False),
        opensearch_enabled=_as_bool(env.get("OPENSEARCH_ENABLED"), False),
        opensearch_endpoint=(env.get("OPENSEARCH_ENDPOINT") or "").strip(),
        opensearch_index=(env.get("OPENSEARCH_INDEX") or "frostlink-emergencies").strip(),
    )
    settings.validate()
    return settings


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached singleton Settings instance."""
    return load_settings()
