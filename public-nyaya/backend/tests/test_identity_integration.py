"""Integration: identity + gazetteer migrations on real MySQL 8.4 (F1.1).

Requires Docker. Run with: pytest -m integration
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from tests.test_db_integration import mysql_url  # noqa: F401  (module-scoped container)

pytestmark = pytest.mark.integration

BACKEND_DIR = Path(__file__).resolve().parent.parent

EXPECTED_TABLES = {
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
}


@pytest.fixture(scope="module")
def db(mysql_url):  # noqa: F811  (fixture import from test_db_integration)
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
        yield conn
    engine.dispose()


def test_all_tables_created(db):
    rows = db.execute(
        text(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = DATABASE()"
        )
    ).scalars()
    assert EXPECTED_TABLES <= set(rows)


def test_gazetteer_seed_counts(db):
    counts = {
        table: db.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one()
        for table in ("states", "districts", "cities", "localities")
    }
    assert counts["states"] == 37
    assert counts["districts"] == 38
    assert counts["cities"] == 38
    assert counts["localities"] == 32


def test_gazetteer_seed_content(db):
    tn = db.execute(
        text("SELECT id FROM states WHERE iso_code = 'IN-TN'")
    ).scalar_one()
    assert tn is not None
    fr = db.execute(text("SELECT name FROM states WHERE iso_code = 'FR'")).scalar_one()
    assert fr == "France"

    districts = db.execute(
        text("SELECT name FROM districts WHERE state_id = :sid ORDER BY name"),
        {"sid": tn},
    ).scalars()
    names = set(districts)
    assert len(names) == 38
    assert {"Chennai", "Coimbatore", "Madurai", "Kanyakumari"} <= names

    chennai_city = db.execute(
        text(
            "SELECT c.id, c.population_band FROM cities c "
            "JOIN districts d ON d.id = c.district_id "
            "WHERE c.name = 'Chennai' AND d.name = 'Chennai'"
        )
    ).one()
    assert chennai_city.population_band == ">1M"

    localities = db.execute(
        text(
            "SELECT COUNT(*) FROM localities l JOIN cities c ON c.id = l.city_id "
            "WHERE c.name = 'Chennai'"
        )
    ).scalar_one()
    assert localities == 32


def test_geometry_columns_are_srid_4326(db):
    rows = db.execute(
        text(
            "SELECT table_name AS table_name, column_name AS column_name, "
            "data_type AS data_type "
            "FROM information_schema.columns "
            "WHERE table_schema = DATABASE() AND column_name = 'centroid_point'"
        )
    ).all()
    by_table = {row.table_name: row.data_type for row in rows}
    for table in ("states", "districts", "cities", "localities"):
        assert table in by_table, table
        assert "point" in by_table[table].lower(), by_table[table]

    # Seeded rows carry SRID 4326.
    srid = db.execute(
        text("SELECT ST_SRID(centroid_point) FROM cities WHERE name = 'Chennai'")
    ).scalar_one()
    assert srid == 4326

    # Spot-check a seeded point round-trips through MySQL geometry functions.
    # MySQL SRID 4326 stores WKT as POINT(lat lng): ST_X is latitude, ST_Y longitude.
    lat, lng = db.execute(
        text(
            "SELECT ST_X(centroid_point), ST_Y(centroid_point) FROM cities WHERE name = 'Chennai'"
        )
    ).one()
    assert abs(lat - 13.08) < 0.01
    assert abs(lng - 80.27) < 0.01


def test_spatial_and_fulltext_indexes_exist(db):
    rows = db.execute(
        text(
            "SELECT table_name AS table_name, index_name AS index_name, index_type AS index_type "
            "FROM information_schema.statistics "
            "WHERE table_schema = DATABASE() GROUP BY table_name, index_name, index_type"
        )
    ).all()
    idx = {(r.table_name, r.index_name): r.index_type for r in rows}
    assert idx[("states", "sp_states_centroid")] == "SPATIAL"
    assert idx[("districts", "sp_districts_centroid")] == "SPATIAL"
    assert idx[("cities", "sp_cities_centroid")] == "SPATIAL"
    assert idx[("localities", "sp_localities_centroid")] == "SPATIAL"
    assert idx[("cities", "ft_cities_name")] == "FULLTEXT"
    assert idx[("localities", "ft_localities_name")] == "FULLTEXT"


def test_foreign_keys_present(db):
    rows = db.execute(
        text(
            "SELECT constraint_name AS constraint_name, table_name AS table_name, "
            "column_name AS column_name, referenced_table_name AS referenced_table_name "
            "FROM information_schema.key_column_usage "
            "WHERE table_schema = DATABASE() AND referenced_table_name IS NOT NULL"
        )
    ).all()
    fk = {(r.table_name, r.column_name): r.referenced_table_name for r in rows}
    assert fk[("districts", "state_id")] == "states"
    assert fk[("cities", "district_id")] == "districts"
    assert fk[("localities", "city_id")] == "cities"
    assert fk[("user_profiles", "user_id")] == "users"
    assert fk[("user_profiles", "home_state_id")] == "states"
    assert fk[("user_profiles", "home_city_id")] == "cities"
    assert fk[("user_sessions", "user_id")] == "users"
    assert fk[("user_consents", "user_id")] == "users"
    assert fk[("email_verifications", "user_id")] == "users"
    assert fk[("deletion_requests", "user_id")] == "users"
    # audit_logs.case_id must NOT be an FK (cases table arrives in Phase 3)
    assert ("audit_logs", "case_id") not in fk


def test_unique_constraints(db):
    rows = db.execute(
        text(
            "SELECT table_name AS table_name, constraint_name AS constraint_name "
            "FROM information_schema.table_constraints "
            "WHERE table_schema = DATABASE() AND constraint_type = 'UNIQUE'"
        )
    ).all()
    uq = {(r.table_name, r.constraint_name) for r in rows}
    assert ("states", "uq_states_iso_code") in uq
    assert ("districts", "uq_districts_state_name") in uq
    assert ("cities", "uq_cities_district_name") in uq
    assert ("localities", "uq_localities_city_name") in uq
    assert ("users", "uq_users_email") in uq
    assert ("users", "uq_users_logical_code") in uq
    # Duplicate email must be rejected
    with pytest.raises(IntegrityError):
        db.execute(
            text(
                "INSERT INTO users (logical_code, email) VALUES ('USR-000001', 'dup@example.com')"
            )
        )
        db.execute(
            text(
                "INSERT INTO users (logical_code, email) VALUES ('USR-000002', 'dup@example.com')"
            )
        )
        db.commit()


def test_system_settings_collate_aligned(db):
    row = db.execute(
        text(
            "SELECT table_collation FROM information_schema.tables "
            "WHERE table_schema = DATABASE() AND table_name = 'system_settings'"
        )
    ).scalar_one()
    assert row == "utf8mb4_0900_ai_ci"
