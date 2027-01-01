"""drive domain (arch §8.3.1–8.3.2, §8.3.5–8.3.6)

Revision ID: 0004
Revises: 0003
Create Date: 2027-01-02

Creates (F2.1):
- drive_connections: one row per (user × Google account) OAuth grant
- drive_folders: LegalLib tree nodes (drive_id is the identity)
- drive_permissions: logical access model (launch: app's own access only)
- drive_sync_logs: audit of every sync/reconciliation operation

Notes:
- ``drive_connections.status`` gains ``pending`` beyond §8.3.1's ENUM: the
  OAuth flow (§9.1, §21.5) inserts pre-authorization rows with
  status='pending' while ``refresh_token_enc`` is NOT NULL, so the state
  must exist in the ENUM (G-13).
- ``drive_documents`` / ``document_versions`` (§8.3.3–8.3.4) are deferred to
  Phase 3 with document upload.
- ``case_id`` on drive_folders / drive_sync_logs is indexed but has no FK:
  the ``cases`` table lands in Phase 3 (same pattern as audit_logs.case_id).
- ``drive_permissions.document_id`` has no FK: ``drive_documents`` lands in
  Phase 3.
- Root-folder uniqueness per connection is enforced in the app (bootstrap
  idempotency, §9.3): MySQL treats NULL parent_id values as distinct in
  unique indexes, so uq_drive_folders_slot cannot protect the root row.
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

CHARSET = "utf8mb4"
COLLATE = "utf8mb4_0900_ai_ci"
NOW3 = sa.text("CURRENT_TIMESTAMP(3)")


def _ts_cols() -> list[sa.Column]:
    return [
        sa.Column("created_at", mysql.DATETIME(fsp=3), server_default=NOW3, nullable=False),
        sa.Column(
            "updated_at",
            mysql.DATETIME(fsp=3),
            server_default=NOW3,
            server_onupdate=NOW3,
            nullable=False,
        ),
    ]


def upgrade() -> None:
    # ------------------------------------------------------------------
    # drive_connections (arch §8.3.1)
    # ------------------------------------------------------------------
    op.create_table(
        "drive_connections",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("user_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("google_subject", sa.String(length=64), nullable=False),
        sa.Column("account_email", sa.String(length=255), nullable=True),
        sa.Column("account_name", sa.String(length=120), nullable=True),
        sa.Column(
            "scope_level",
            mysql.ENUM("app_scoped", "read_only_import", name="drive_connections_scope_level"),
            server_default="app_scoped",
            nullable=False,
        ),
        sa.Column(
            "status",
            mysql.ENUM(
                "pending",
                "active",
                "refresh_failed",
                "revoked",
                "disconnected",
                name="drive_connections_status",
            ),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("root_folder_id", sa.String(length=64), nullable=True),
        # Envelope-encrypted refresh token (§9.5): ciphertext + GCM nonce +
        # KEK version. Never plaintext at rest; destroyed on disconnect.
        sa.Column("refresh_token_enc", mysql.VARBINARY(length=1024), nullable=False),
        sa.Column("token_nonce", mysql.VARBINARY(length=12), nullable=False),
        sa.Column("token_key_version", sa.SmallInteger(), server_default="1", nullable=False),
        sa.Column("access_expires_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column("last_valid_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column("last_refresh_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column("revoked_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column("disconnect_reason", sa.String(length=64), nullable=True),
        *_ts_cols(),
        sa.PrimaryKeyConstraint("id", name="pk_drive_connections"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_drive_connections_user_id_users"
        ),
        sa.UniqueConstraint(
            "user_id", "google_subject", name="uq_drive_connections_user_subject"
        ),
        sa.Index("ix_drive_connections_status_last_valid", "status", "last_valid_at"),
        mysql_charset=CHARSET,
        mysql_collate=COLLATE,
    )

    # ------------------------------------------------------------------
    # drive_folders (arch §8.3.2)
    # ------------------------------------------------------------------
    op.create_table(
        "drive_folders",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("drive_id", sa.String(length=64), nullable=False),
        sa.Column("connection_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("parent_id", mysql.BIGINT(unsigned=True), nullable=True),
        # No FK: `cases` lands in Phase 3 (constraint added there).
        sa.Column("case_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("slot_code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column(
            "status",
            mysql.ENUM(
                "pending", "created", "missing", "error", name="drive_folders_status"
            ),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("created_in_drive_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column("last_checked_at", mysql.DATETIME(fsp=3), nullable=True),
        *_ts_cols(),
        sa.PrimaryKeyConstraint("id", name="pk_drive_folders"),
        sa.ForeignKeyConstraint(
            ["connection_id"],
            ["drive_connections.id"],
            name="fk_drive_folders_connection_id",
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"], ["drive_folders.id"], name="fk_drive_folders_parent_id"
        ),
        sa.UniqueConstraint("drive_id", name="uq_drive_folders_drive_id"),
        sa.UniqueConstraint(
            "connection_id", "parent_id", "slot_code", name="uq_drive_folders_slot"
        ),
        sa.Index("ix_drive_folders_case_slot", "case_id", "slot_code"),
        mysql_charset=CHARSET,
        mysql_collate=COLLATE,
    )

    # ------------------------------------------------------------------
    # drive_permissions (arch §8.3.5)
    # ------------------------------------------------------------------
    op.create_table(
        "drive_permissions",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("folder_id", mysql.BIGINT(unsigned=True), nullable=True),
        # No FK: `drive_documents` lands in Phase 3 (constraint added there).
        sa.Column("document_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column(
            "grantee_type",
            mysql.ENUM(
                "app_service",
                "user",
                "lawyer",
                "firm_staff",
                name="drive_permissions_grantee_type",
            ),
            nullable=False,
        ),
        sa.Column("grantee_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column(
            "permission",
            mysql.ENUM("view", "comment", "edit", name="drive_permissions_permission"),
            nullable=False,
        ),
        sa.Column("granted_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("granted_at", mysql.DATETIME(fsp=3), server_default=NOW3, nullable=False),
        sa.Column("expires_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column("revoked_at", mysql.DATETIME(fsp=3), nullable=True),
        *_ts_cols(),
        sa.PrimaryKeyConstraint("id", name="pk_drive_permissions"),
        sa.ForeignKeyConstraint(
            ["folder_id"], ["drive_folders.id"], name="fk_drive_permissions_folder_id"
        ),
        sa.ForeignKeyConstraint(
            ["granted_by"], ["users.id"], name="fk_drive_permissions_granted_by_users"
        ),
        sa.Index(
            "ix_drive_permissions_grantee", "grantee_type", "grantee_id", "revoked_at"
        ),
        mysql_charset=CHARSET,
        mysql_collate=COLLATE,
    )

    # ------------------------------------------------------------------
    # drive_sync_logs (arch §8.3.6)
    # ------------------------------------------------------------------
    op.create_table(
        "drive_sync_logs",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("connection_id", mysql.BIGINT(unsigned=True), nullable=False),
        # No FK: `cases` lands in Phase 3 (constraint added there).
        sa.Column("case_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column(
            "trigger",
            mysql.ENUM(
                "scheduled",
                "reconnect",
                "manual",
                "post_upload",
                "post_delete",
                name="drive_sync_logs_trigger",
            ),
            nullable=False,
        ),
        sa.Column("started_at", mysql.DATETIME(fsp=3), server_default=NOW3, nullable=False),
        sa.Column("finished_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column("files_scanned", sa.Integer(), nullable=True),
        sa.Column("files_added", sa.Integer(), nullable=True),
        sa.Column("files_changed", sa.Integer(), nullable=True),
        sa.Column("files_trashed", sa.Integer(), nullable=True),
        sa.Column("errors", sa.JSON(), nullable=True),
        sa.Column(
            "status",
            mysql.ENUM(
                "running", "ok", "partial", "failed", name="drive_sync_logs_status"
            ),
            server_default="running",
            nullable=False,
        ),
        *_ts_cols(),
        sa.PrimaryKeyConstraint("id", name="pk_drive_sync_logs"),
        sa.ForeignKeyConstraint(
            ["connection_id"],
            ["drive_connections.id"],
            name="fk_drive_sync_logs_connection_id",
        ),
        sa.Index(
            "ix_drive_sync_logs_conn_started", "connection_id", sa.text("started_at DESC")
        ),
        sa.Index("ix_drive_sync_logs_case_started", "case_id", sa.text("started_at DESC")),
        mysql_charset=CHARSET,
        mysql_collate=COLLATE,
    )


def downgrade() -> None:
    for table in ("drive_sync_logs", "drive_permissions", "drive_folders", "drive_connections"):
        op.drop_table(table)
