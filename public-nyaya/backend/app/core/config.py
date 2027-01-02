"""Application settings (pydantic-settings, NYAYA_ env prefix)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="NYAYA_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- Core ---
    env: Literal["development", "staging", "production"] = "development"
    log_level: str = "INFO"
    secret_key: SecretStr = SecretStr("")
    session_cookie_name: str = "nl_session"
    session_ttl_citizen_days: int = 30
    session_ttl_admin_hours: int = 12

    # --- Infrastructure ---
    database_url: str = (
        "mysql+pymysql://nyaya:nyaya_dev@localhost:3306/nyaya?charset=utf8mb4"
    )
    redis_url: str = "redis://localhost:6379/0"

    # --- Public URLs ---
    public_base_url: str = "http://localhost:5173"

    # --- Rate limiting (arch §23.3: auth 10/min/IP+email, general 300/min) ---
    auth_rate_limit_per_min: int = 10
    general_rate_limit_per_min: int = 300

    # --- Google Drive (Phase 2) ---
    drive_client_id: str = ""
    drive_client_secret: str = ""
    drive_redirect_uri: str = "http://localhost:8000/api/v1/drive/callback"
    drive_scope: str = "https://www.googleapis.com/auth/drive.file"
    drive_token_kek: str = ""
    #: Current KEK version (§9.5 rotation); archived KEKs live in
    #: ``NYAYA_DRIVE_TOKEN_KEK_V<n>`` env vars (n < current).
    drive_token_key_version: int = 1

    # --- AI model endpoint (Phase 4) ---
    model_endpoint_url: str = ""
    model_api_key: str = ""
    model_name: str = ""

    # --- Payments (Phase 6) ---
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""

    # --- Email (Phase 1) ---
    ses_region: str = "ap-south-1"
    ses_access_key_id: str = ""
    ses_secret_access_key: str = ""
    email_from: str = "noreply@nyaya.example"

    # --- Observability ---
    sentry_dsn: str = ""
    metrics_enabled: bool = True

    @property
    def is_production(self) -> bool:
        return self.env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
