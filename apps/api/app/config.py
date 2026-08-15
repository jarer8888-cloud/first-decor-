"""Application settings, loaded from the environment."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET_KEY = "dev-secret-change-me"
MIN_SECRET_KEY_BYTES = 32

# Upload allowlist. Deliberately narrow: these are the formats customs paperwork
# actually arrives in. Widening this list is a security decision, not a convenience.
DEFAULT_ALLOWED_CONTENT_TYPES = (
    "application/pdf",
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/tiff",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",  # .docx
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",  # .xlsx
    "application/vnd.ms-excel",  # .xls
    "text/csv",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "test", "production"] = "development"

    # Signs session cookies. Must be overridden outside development; see the
    # validator below, which refuses to start production with a weak key.
    secret_key: str = DEV_SECRET_KEY
    access_token_ttl_minutes: int = 720
    session_cookie_name: str = "cda_session"

    database_url: str = "postgresql+psycopg://customs:customs@localhost:5432/customs"

    # Provisioned for the Phase 1 extraction queue. Phase 0 only health-checks it,
    # and a Redis outage must not fail liveness.
    redis_url: str = "redis://localhost:6379/0"

    storage_backend: Literal["s3", "local"] = "local"
    s3_endpoint_url: str | None = None
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    s3_bucket: str = "customs-documents"
    s3_region: str = "us-east-1"
    local_storage_dir: str = "var/documents"

    max_upload_bytes: int = 25 * 1024 * 1024
    allowed_content_types: tuple[str, ...] = DEFAULT_ALLOWED_CONTENT_TYPES

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @model_validator(mode="after")
    def _reject_weak_production_secret(self) -> Settings:
        """Fail fast rather than sign customs sessions with a guessable key."""
        if self.app_env == "production":
            if self.secret_key == DEV_SECRET_KEY:
                raise ValueError("SECRET_KEY must be overridden in production")
            if len(self.secret_key.encode("utf-8")) < MIN_SECRET_KEY_BYTES:
                raise ValueError(
                    f"SECRET_KEY must be at least {MIN_SECRET_KEY_BYTES} bytes in production "
                    "(generate with: openssl rand -hex 32)"
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
