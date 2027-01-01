"""Integration: drive domain schema (F2.1) — real MySQL 8.4 via Testcontainers.

Verifies the structural contract of migration 0004 (arch §8.3.1–8.3.2,
§8.3.5–8.3.6):
- the four launch tables exist; drive_documents/document_versions deferred
- ``slot_code`` structural column present (varchar(80), NOT NULL)
- G-13: ``drive_connections.status`` ENUM includes ``pending``
- unique constraints, named indexes (incl. DESC), foreign keys
- no FK on ``case_id`` / ``document_id`` (Phase 3 tables)
- functional: unique + FK constraints actually reject violations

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

DRIVE_TABLES = ("drive_connections", "drive_folders", "drive_permissions", "drive_sync_logs")


@pytest.fixture(scope="module")
def engine(mysql_url):  # noqa: F811  (fixture import from test_db_integration)
    env = {**os.environ, "NYAYA_DATABASE_URL": mysql_url}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    eng = create_engine(mysql_url)
    yield eng
    eng.dispose()


# --- helpers -----------------------------------------------------------------


def _columns(conn, table: str) -> dict[str, dict[str, str]]:
    rows = conn.execute(
        text(
            "SELECT COLUMN_NAME AS col, COLUMN_TYPE AS type, IS_NULLABLE AS nullable,"
            " COLUMN_DEFAULT AS default_val FROM INFORMATION_SCHEMA.COLUMNS"
            " WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t"
        ),
        {"t": table},
    ).fetchall()
    return {r.col: {"type": r.type, "nullable": r.nullable, "default": r.default_val} for r in rows}


def _enums(conn, table: str, column: str) -> list[str]:
    row = conn.execute(
        text(
            "SELECT COLUMN_TYPE AS ct FROM INFORMATION_SCHEMA.COLUMNS"
            " WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t AND COLUMN_NAME = :c"
        ),
        {"t": table, "c": column},
    ).scalar_one()
    assert row.startswith("enum("), (table, column, row)
    return [v.strip("'") for v in row[len("enum(") : -1].split(",")]


def _indexes(conn, table: str) -> dict[str, list[str]]:
    rows = conn.execute(
        text(
            "SELECT INDEX_NAME AS idx, GROUP_CONCAT(COLUMN_NAME ORDER BY SEQ_IN_INDEX) AS cols,"
            " NON_UNIQUE AS non_unique FROM INFORMATION_SCHEMA.STATISTICS"
            " WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t"
            " GROUP BY INDEX_NAME, NON_UNIQUE"
        ),
        {"t": table},
    ).fetchall()
    return {r.idx: {"cols": r.cols.split(","), "unique": not r.non_unique} for r in rows}


def _fks(conn, table: str) -> dict[str, str]:
    rows = conn.execute(
        text(
            "SELECT COLUMN_NAME AS col, REFERENCED_TABLE_NAME AS ref"
            " FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE"
            " WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :t"
            " AND REFERENCED_TABLE_NAME IS NOT NULL"
        ),
        {"t": table},
    ).fetchall()
    return {r.col: r.ref for r in rows}


# --- table presence ------------------------------------------------------------


def test_drive_tables_exist(engine):
    with engine.connect() as conn:
        tables = {
            r[0]
            for r in conn.execute(text("SHOW TABLES LIKE 'drive%'"))
        }
    assert tables == set(DRIVE_TABLES)
    # Deferred to Phase 3 (document upload).
    assert "drive_documents" not in tables
    assert "document_versions" not in tables


def test_slot_code_structural_columns(engine):
    with engine.connect() as conn:
        cols = _columns(conn, "drive_folders")
    slot = cols["slot_code"]
    assert slot["type"] == "varchar(80)"
    assert slot["nullable"] == "NO"
    # drive_id is the identity (§8.3.2); name is display-only.
    assert cols["drive_id"]["type"] == "varchar(64)"
    assert cols["drive_id"]["nullable"] == "NO"
    assert cols["name"]["nullable"] == "NO"


def test_g13_pending_status_in_enum(engine):
    """G-13: §8.3.1's ENUM omits 'pending' but the OAuth flow (§9.1/§21.5)
    inserts pre-authorization rows with status='pending'."""
    with engine.connect() as conn:
        status = _enums(conn, "drive_connections", "status")
    assert status == ["pending", "active", "refresh_failed", "revoked", "disconnected"]
    assert "pending" in status


def test_other_enum_values(engine):
    with engine.connect() as conn:
        assert _enums(conn, "drive_connections", "scope_level") == [
            "app_scoped",
            "read_only_import",
        ]
        assert _enums(conn, "drive_folders", "status") == [
            "pending",
            "created",
            "missing",
            "error",
        ]
        assert _enums(conn, "drive_permissions", "grantee_type") == [
            "app_service",
            "user",
            "lawyer",
            "firm_staff",
        ]
        assert _enums(conn, "drive_permissions", "permission") == ["view", "comment", "edit"]
        assert _enums(conn, "drive_sync_logs", "trigger") == [
            "scheduled",
            "reconnect",
            "manual",
            "post_upload",
            "post_delete",
        ]
        assert _enums(conn, "drive_sync_logs", "status") == ["running", "ok", "partial", "failed"]


# --- constraints ---------------------------------------------------------------


def test_unique_constraints(engine):
    with engine.connect() as conn:
        conn_idx = _indexes(conn, "drive_connections")
        folder_idx = _indexes(conn, "drive_folders")
    assert conn_idx["uq_drive_connections_user_subject"]["cols"] == [
        "user_id",
        "google_subject",
    ]
    assert conn_idx["uq_drive_connections_user_subject"]["unique"]
    assert folder_idx["uq_drive_folders_drive_id"]["cols"] == ["drive_id"]
    assert folder_idx["uq_drive_folders_drive_id"]["unique"]
    assert folder_idx["uq_drive_folders_slot"]["cols"] == [
        "connection_id",
        "parent_id",
        "slot_code",
    ]
    assert folder_idx["uq_drive_folders_slot"]["unique"]


def test_named_indexes(engine):
    with engine.connect() as conn:
        conn_idx = _indexes(conn, "drive_connections")
        folder_idx = _indexes(conn, "drive_folders")
        perm_idx = _indexes(conn, "drive_permissions")
        sync_idx = _indexes(conn, "drive_sync_logs")
    assert conn_idx["ix_drive_connections_status_last_valid"]["cols"] == [
        "status",
        "last_valid_at",
    ]
    assert folder_idx["ix_drive_folders_case_slot"]["cols"] == ["case_id", "slot_code"]
    assert perm_idx["ix_drive_permissions_grantee"]["cols"] == [
        "grantee_type",
        "grantee_id",
        "revoked_at",
    ]
    assert sync_idx["ix_drive_sync_logs_conn_started"]["cols"] == ["connection_id", "started_at"]
    assert sync_idx["ix_drive_sync_logs_case_started"]["cols"] == ["case_id", "started_at"]


def test_desc_index_direction(engine):
    """§8.3.6 indexes are (…, started_at DESC) — newest-first scans."""
    with engine.connect() as conn:
        ddl = conn.execute(text("SHOW CREATE TABLE drive_sync_logs")).one()[1]
    assert "`started_at` DESC" in ddl


def test_foreign_keys(engine):
    with engine.connect() as conn:
        assert _fks(conn, "drive_connections") == {"user_id": "users"}
        assert _fks(conn, "drive_folders") == {
            "connection_id": "drive_connections",
            "parent_id": "drive_folders",
        }
        assert _fks(conn, "drive_permissions") == {
            "folder_id": "drive_folders",
            "granted_by": "users",
        }
        assert _fks(conn, "drive_sync_logs") == {"connection_id": "drive_connections"}
    # Phase 3 tables: no FK yet (same pattern as audit_logs.case_id).
    with engine.connect() as conn:
        assert "case_id" not in _fks(conn, "drive_folders")
        assert "case_id" not in _fks(conn, "drive_sync_logs")
        assert "document_id" not in _fks(conn, "drive_permissions")


def test_created_updated_on_every_table(engine):
    with engine.connect() as conn:
        for table in DRIVE_TABLES:
            cols = _columns(conn, table)
            for ts in ("created_at", "updated_at"):
                assert cols[ts]["type"] == "datetime(3)", (table, ts)
                assert cols[ts]["nullable"] == "NO", (table, ts)


def test_token_columns(engine):
    """§9.5 envelope: ciphertext + GCM nonce + KEK version, all NOT NULL."""
    with engine.connect() as conn:
        cols = _columns(conn, "drive_connections")
    assert cols["refresh_token_enc"]["type"] == "varbinary(1024)"
    assert cols["refresh_token_enc"]["nullable"] == "NO"
    assert cols["token_nonce"]["type"] == "varbinary(12)"
    assert cols["token_nonce"]["nullable"] == "NO"
    assert cols["token_key_version"]["type"] == "smallint"
    assert cols["token_key_version"]["nullable"] == "NO"
    assert cols["token_key_version"]["default"] == "1"


# --- functional: constraints really fire ----------------------------------------


def test_unique_constraint_rejects_duplicate_account(engine):
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (logical_code, email) VALUES ('USR-900001',"
                " 'drive.schema.1@example.com')"
            )
        )
        uid = conn.execute(text("SELECT LAST_INSERT_ID()")).scalar_one()
        conn.execute(
            text(
                "INSERT INTO drive_connections (user_id, google_subject, refresh_token_enc,"
                " token_nonce, token_key_version) VALUES (:uid, 'sub-1', X'00', X'00', 1)"
            ),
            {"uid": uid},
        )
        cid = conn.execute(text("SELECT LAST_INSERT_ID()")).scalar_one()
        # Same (user, Google account) twice → rejected (M-3.1: one row per grant).
        with pytest.raises(IntegrityError):
            conn.execute(
                text(
                    "INSERT INTO drive_connections (user_id, google_subject,"
                    " refresh_token_enc, token_nonce, token_key_version)"
                    " VALUES (:uid, 'sub-1', X'00', X'00', 1)"
                ),
                {"uid": uid},
            )
        # Same slot under the same parent → rejected (§8.3.2 one folder per slot).
        conn.execute(
            text(
                "INSERT INTO drive_folders (drive_id, connection_id, slot_code, name)"
                " VALUES ('g-root', :cid, 'root', 'LegalLib')"
            ),
            {"cid": cid},
        )
        root_id = conn.execute(text("SELECT LAST_INSERT_ID()")).scalar_one()
        conn.execute(
            text(
                "INSERT INTO drive_folders (drive_id, connection_id, parent_id, slot_code,"
                " name) VALUES ('g-child-1', :cid, :pid, '10_cases', '10_Cases')"
            ),
            {"cid": cid, "pid": root_id},
        )
        with pytest.raises(IntegrityError):
            conn.execute(
                text(
                    "INSERT INTO drive_folders (drive_id, connection_id, parent_id, slot_code,"
                    " name) VALUES ('g-child-2', :cid, :pid, '10_cases', '10_Cases')"
                ),
                {"cid": cid, "pid": root_id},
            )


def test_fk_enforced_on_drive_folders(engine):
    with engine.begin() as conn:
        with pytest.raises(IntegrityError):
            conn.execute(
                text(
                    "INSERT INTO drive_folders (drive_id, connection_id, slot_code, name)"
                    " VALUES ('g-bogus', 999999, 'x', 'x')"
                )
            )
    # And the pending status default landed on the earlier row.
    with engine.connect() as conn:
        status = conn.execute(
            text("SELECT status FROM drive_connections WHERE google_subject = 'sub-1'")
        ).scalar_one()
    assert status == "pending"
