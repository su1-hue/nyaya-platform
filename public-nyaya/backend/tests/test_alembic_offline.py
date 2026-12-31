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
