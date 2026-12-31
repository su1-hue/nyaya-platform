"""Settings: NYAYA_ prefix, defaults, env overrides (F0.2 verification)."""

from __future__ import annotations

from app.core.config import Settings, get_settings

_KNOWN_VARS = [
    "NYAYA_ENV",
    "NYAYA_LOG_LEVEL",
    "NYAYA_SECRET_KEY",
    "NYAYA_SESSION_COOKIE_NAME",
    "NYAYA_SESSION_TTL_CITIZEN_DAYS",
    "NYAYA_SESSION_TTL_ADMIN_HOURS",
    "NYAYA_DATABASE_URL",
    "NYAYA_REDIS_URL",
]


def _clean_env(monkeypatch) -> None:
    for var in _KNOWN_VARS:
        monkeypatch.delenv(var, raising=False)


def test_defaults(monkeypatch):
    _clean_env(monkeypatch)
    s = Settings()
    assert s.env == "development"
    assert s.is_production is False
    assert s.log_level == "INFO"
    assert s.session_cookie_name == "nl_session"
    assert s.session_ttl_citizen_days == 30
    assert s.session_ttl_admin_hours == 12
    assert s.database_url.startswith("mysql+pymysql://")
    assert s.redis_url == "redis://localhost:6379/0"
    assert s.metrics_enabled is True


def test_env_prefix_override(monkeypatch):
    _clean_env(monkeypatch)
    monkeypatch.setenv("NYAYA_ENV", "production")
    monkeypatch.setenv("NYAYA_REDIS_URL", "redis://example:6380/2")
    monkeypatch.setenv("NYAYA_SESSION_TTL_ADMIN_HOURS", "6")
    s = Settings()
    assert s.is_production is True
    assert s.redis_url == "redis://example:6380/2"
    assert s.session_ttl_admin_hours == 6


def test_unknown_env_vars_ignored(monkeypatch):
    _clean_env(monkeypatch)
    monkeypatch.setenv("NYAYA_NOT_A_REAL_SETTING", "x")
    s = Settings()
    assert s.env == "development"


def test_get_settings_is_cached():
    assert get_settings() is get_settings()
