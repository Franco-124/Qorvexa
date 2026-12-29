"""Backend settings, read from ``QORVEXA_*`` environment variables."""

from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]

_DATABASE_SCHEME = "postgresql+asyncpg://"
MAX_RETENTION_DAYS = 3650


class Settings(BaseSettings):
    """Process configuration. Environment variables only; no config files."""

    model_config = SettingsConfigDict(env_prefix="QORVEXA_", frozen=True, extra="ignore")

    database_url: SecretStr
    log_level: LogLevel = "INFO"
    # Where users open the dashboard. Its scheme decides the cookie's Secure flag.
    public_url: AnyHttpUrl = AnyHttpUrl("http://localhost:3000")
    # For projects without their own retention. 0 keeps data forever.
    retention_days: int = Field(default=30, ge=0, le=MAX_RETENTION_DAYS)
    # Ingestion limits: request body, each captured input or output as JSON text, and requests
    # per second and API key (bursts can be twice as large).
    max_body_bytes: int = Field(default=1024 * 1024, ge=1)
    max_content_chars: int = Field(default=32_000, ge=1)
    ingest_rate_per_key: int = Field(default=200, ge=1)
    # Longest time for each SQL statement of the analytics endpoints (ADR 0010).
    analytics_timeout_seconds: int = Field(default=10, ge=1)
    # Read only by `qorvexa-admin bootstrap`, and only while no admin exists (ADR 0006).
    admin_email: str | None = None
    admin_password: SecretStr | None = None

    @field_validator("database_url")
    @classmethod
    def _require_asyncpg_url(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith(_DATABASE_SCHEME):
            raise ValueError(f"must start with {_DATABASE_SCHEME}")
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper_log_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value
