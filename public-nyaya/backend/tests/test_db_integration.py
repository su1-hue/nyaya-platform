"""Integration: real MySQL 8.4 via Testcontainers — migration from zero + seeds.

Requires Docker. Run with: pytest -m integration
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from testcontainers.community.mysql import MySqlContainer

pytestmark = pytest.mark.integration

BACKEND_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def mysql_url():
    with MySqlContainer(
        "mysql:8.4",
        dialect="pymysql",
        username="nyaya",
        password="nyaya_test_pw",
        dbname="nyaya",
    ) as container:
        yield container.get_connection_url()


def _as_json(value):
    return json.loads(value) if isinstance(value, str) else value


def test_alembic_upgrade_from_zero_and_seeds(mysql_url):
    env = {**os.environ, "NYAYA_DATABASE_URL": mysql_url}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr

    engine = create_engine(mysql_url)
    with engine.connect() as conn:
        rows = dict(
            conn.execute(text("SELECT setting_key, value FROM system_settings")).fetchall()
        )
    engine.dispose()

    assert set(rows) == {
        "case_number_prefix",
        "drive_folder_template",
        "recommendation_weights_v1",
        "terms_current_version",
    }
    assert _as_json(rows["case_number_prefix"]) == "91"
    assert _as_json(rows["terms_current_version"]) == "2026.12.29-1"
    weights = _as_json(rows["recommendation_weights_v1"])
    assert abs(sum(weights.values()) - 1.0) < 1e-9
    template = _as_json(rows["drive_folder_template"])
    assert template["root"] == "LegalLib"
    assert len(template["case_slots"]) == 8
