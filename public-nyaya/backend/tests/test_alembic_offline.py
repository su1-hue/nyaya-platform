"""Alembic migration sanity without a database (offline SQL generation)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent


def test_offline_sql_generates_create_table():
    env = {**os.environ, "NYAYA_DATABASE_URL": "mysql+pymysql://u:p@localhost:3306/nyaya"}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "base:head", "--sql"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "CREATE TABLE system_settings" in result.stdout
    assert "utf8mb4" in result.stdout
    # Seed rows are intentionally skipped in offline mode (JSON literals);
    # they are verified against real MySQL in test_db_integration.py.
    assert "INSERT INTO system_settings" not in result.stdout


def test_offline_sql_generates_identity_and_gazetteer_ddl():
    env = {**os.environ, "NYAYA_DATABASE_URL": "mysql+pymysql://u:p@localhost:3306/nyaya"}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "base:head", "--sql"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    out = result.stdout

    # All 12 F1.1 tables (arch §8.1, §8.5.1–8.5.4, §8.8.1)
    for table in (
        "states",
        "districts",
        "cities",
        "localities",
        "users",
        "user_profiles",
        "user_roles",
        "user_sessions",
        "user_consents",
        "email_verifications",
        "deletion_requests",
        "audit_logs",
    ):
        assert f"CREATE TABLE {table} (" in out, table

    # Geo conventions (arch §8.0): WGS84 points, spatial + fulltext indexes
    assert "POINT SRID 4326" in out
    assert "CREATE SPATIAL INDEX sp_states_centroid ON states (centroid_point);" in out
    assert "CREATE SPATIAL INDEX sp_cities_centroid ON cities (centroid_point);" in out
    assert "CREATE FULLTEXT INDEX ft_cities_name ON cities (name);" in out
    assert "CREATE FULLTEXT INDEX ft_localities_name ON localities (name);" in out

    # Enums and key constraints
    assert "ENUM('citizen','lawyer','admin'" in out
    assert (
        "ENUM('platform_terms','ai_processing','drive_access','lawyer_contact','marketing'" in out
    )
    assert "CONSTRAINT uq_users_email UNIQUE (email)" in out
    assert "CONSTRAINT uq_districts_state_name UNIQUE (state_id, name)" in out
    assert (
        "CONSTRAINT fk_user_sessions_user_id_users FOREIGN KEY(user_id) "
        "REFERENCES users (id)" in out
    )
    # audit_logs.case_id: indexed, no FK (cases table arrives in Phase 3)
    assert "REFERENCES cases" not in out
    assert (
        "CREATE INDEX ix_audit_logs_case_occurred ON audit_logs (case_id, occurred_at DESC);" in out
    )

    # §8.0 collate convention applied to the 0001 table as well
    assert (
        "ALTER TABLE system_settings CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"
        in out
    )

    # Gazetteer seed rows are skipped in offline mode (ST_GeomFromText + FK lookups)
    assert "INSERT INTO states" not in out
