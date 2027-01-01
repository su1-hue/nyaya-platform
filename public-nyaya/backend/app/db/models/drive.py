"""Drive domain models (arch §8.3.1–8.3.2, §8.3.5–8.3.6).

Launch tables (F2.1): drive_connections, drive_folders, drive_permissions,
drive_sync_logs. ``drive_documents`` / ``document_versions`` (§8.3.3–8.3.4)
land with document upload in Phase 3.

Notes:
- ``drive_connections.status`` gains ``pending`` beyond §8.3.1's ENUM: the
  OAuth flow (§9.1, §21.5) inserts pre-authorization rows with
  ``status='pending'`` and ``refresh_token_enc`` is NOT NULL, so the state
  must exist in the ENUM (G-13).
- ``case_id`` columns carry no FK yet: ``cases`` lands in Phase 3; the
  constraint is added there (same pattern as ``audit_logs.case_id``).
- ``drive_permissions.document_id`` has no FK: ``drive_documents`` lands in
  Phase 3.
- Root-folder uniqueness per connection is enforced in the app (bootstrap
  idempotency, §9.3): MySQL unique indexes treat NULL ``parent_id`` values
  as distinct, so the ``(connection_id, parent_id, slot_code)`` index cannot
  protect the root row.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    Enum,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import DT3, BigIntUnsigned

_NOW3 = "CURRENT_TIMESTAMP(3)"


class DriveConnection(Base):
    """One row per (user × Google account) OAuth grant — arch §8.3.1.

    A user may connect multiple Google accounts; each case pins one
    connection. Only the refresh token is persisted at rest, envelope-
    encrypted (§9.5); the access token lives in a short-lived cache only.
    """

    __tablename__ = "drive_connections"

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigIntUnsigned,
        ForeignKey("users.id", name="fk_drive_connections_user_id_users"),
        nullable=False,
    )
    google_subject: Mapped[str] = mapped_column(String(64), nullable=False)
    account_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    account_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    scope_level: Mapped[str] = mapped_column(
        Enum("app_scoped", "read_only_import", name="drive_connections_scope_level"),
        nullable=False,
        default="app_scoped",
    )
    status: Mapped[str] = mapped_column(
        Enum(
            "pending",
            "active",
            "refresh_failed",
            "revoked",
            "disconnected",
            name="drive_connections_status",
        ),
        nullable=False,
        default="pending",
    )
    root_folder_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Envelope-encrypted refresh token (§9.5): ciphertext + GCM nonce + KEK
    # version. Never plaintext at rest; destroyed on disconnect (§22.7).
    refresh_token_enc: Mapped[bytes] = mapped_column(LargeBinary(1024), nullable=False)
    token_nonce: Mapped[bytes] = mapped_column(LargeBinary(12), nullable=False)
    token_key_version: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    access_expires_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)
    last_valid_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)
    last_refresh_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)
    disconnect_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DT3, nullable=False, server_default=_NOW3)
    updated_at: Mapped[datetime] = mapped_column(
        DT3, nullable=False, server_default=_NOW3, server_onupdate=_NOW3
    )

    __table_args__ = (
        # One row per (user × Google account) — M-3.1 multiple accounts.
        UniqueConstraint("user_id", "google_subject", name="uq_drive_connections_user_subject"),
        # Re-authorization sweep (§9.6): find stale active connections.
        Index("ix_drive_connections_status_last_valid", "status", "last_valid_at"),
    )


class DriveFolder(Base):
    """A node of the LegalLib tree — arch §8.3.2.

    The Google folder ID (``drive_id``) is the identity; ``name`` is
    display-only. ``slot_code`` is the structural truth (§9.4 rule 3).
    """

    __tablename__ = "drive_folders"

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True, autoincrement=True)
    drive_id: Mapped[str] = mapped_column(String(64), nullable=False)
    connection_id: Mapped[int] = mapped_column(
        BigIntUnsigned,
        ForeignKey("drive_connections.id", name="fk_drive_folders_connection_id"),
        nullable=False,
    )
    parent_id: Mapped[int | None] = mapped_column(
        BigIntUnsigned,
        ForeignKey("drive_folders.id", name="fk_drive_folders_parent_id"),
        nullable=True,
    )
    # No FK: `cases` lands in Phase 3 (constraint added there).
    case_id: Mapped[int | None] = mapped_column(BigIntUnsigned, nullable=True)
    slot_code: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        Enum("pending", "created", "missing", "error", name="drive_folders_status"),
        nullable=False,
        default="pending",
    )
    created_in_drive_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DT3, nullable=False, server_default=_NOW3)
    updated_at: Mapped[datetime] = mapped_column(
        DT3, nullable=False, server_default=_NOW3, server_onupdate=_NOW3
    )

    __table_args__ = (
        UniqueConstraint("drive_id", name="uq_drive_folders_drive_id"),
        # One folder per slot per parent (§8.3.2). NULL parent_id rows (roots)
        # are additionally protected by app-level bootstrap idempotency.
        UniqueConstraint(
            "connection_id", "parent_id", "slot_code", name="uq_drive_folders_slot"
        ),
        Index("ix_drive_folders_case_slot", "case_id", "slot_code"),
    )


class DrivePermission(Base):
    """Logical access model for the LegalLib tree — arch §8.3.5.

    Launch rows cover the app's own access (owner user + app service); the
    table is the extension point for future sharing (lawyer view, O-5).
    """

    __tablename__ = "drive_permissions"

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True, autoincrement=True)
    folder_id: Mapped[int | None] = mapped_column(
        BigIntUnsigned,
        ForeignKey("drive_folders.id", name="fk_drive_permissions_folder_id"),
        nullable=True,
    )
    # No FK: `drive_documents` lands in Phase 3 (constraint added there).
    document_id: Mapped[int | None] = mapped_column(BigIntUnsigned, nullable=True)
    grantee_type: Mapped[str] = mapped_column(
        Enum(
            "app_service", "user", "lawyer", "firm_staff",
            name="drive_permissions_grantee_type",
        ),
        nullable=False,
    )
    grantee_id: Mapped[int | None] = mapped_column(BigIntUnsigned, nullable=True)
    permission: Mapped[str] = mapped_column(
        Enum("view", "comment", "edit", name="drive_permissions_permission"),
        nullable=False,
    )
    granted_by: Mapped[int] = mapped_column(
        BigIntUnsigned,
        ForeignKey("users.id", name="fk_drive_permissions_granted_by_users"),
        nullable=False,
    )
    granted_at: Mapped[datetime] = mapped_column(DT3, nullable=False, server_default=_NOW3)
    expires_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DT3, nullable=False, server_default=_NOW3)
    updated_at: Mapped[datetime] = mapped_column(
        DT3, nullable=False, server_default=_NOW3, server_onupdate=_NOW3
    )

    __table_args__ = (
        Index(
            "ix_drive_permissions_grantee",
            "grantee_type",
            "grantee_id",
            "revoked_at",
        ),
    )


class DriveSyncLog(Base):
    """Audit of every sync/reconciliation operation — arch §8.3.6.

    Supports the account-recovery story (§9.9): after reconnect, a
    full-tree rescan diffs Drive reality against the register tables.
    """

    __tablename__ = "drive_sync_logs"

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True, autoincrement=True)
    connection_id: Mapped[int] = mapped_column(
        BigIntUnsigned,
        ForeignKey("drive_connections.id", name="fk_drive_sync_logs_connection_id"),
        nullable=False,
    )
    # No FK: `cases` lands in Phase 3 (constraint added there).
    case_id: Mapped[int | None] = mapped_column(BigIntUnsigned, nullable=True)
    trigger: Mapped[str] = mapped_column(
        Enum(
            "scheduled", "reconnect", "manual", "post_upload", "post_delete",
            name="drive_sync_logs_trigger",
        ),
        nullable=False,
    )
    started_at: Mapped[datetime] = mapped_column(DT3, nullable=False, server_default=_NOW3)
    finished_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)
    files_scanned: Mapped[int | None] = mapped_column(Integer, nullable=True)
    files_added: Mapped[int | None] = mapped_column(Integer, nullable=True)
    files_changed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    files_trashed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    errors: Mapped[list | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(
        Enum("running", "ok", "partial", "failed", name="drive_sync_logs_status"),
        nullable=False,
        default="running",
    )
    created_at: Mapped[datetime] = mapped_column(DT3, nullable=False, server_default=_NOW3)
    updated_at: Mapped[datetime] = mapped_column(
        DT3, nullable=False, server_default=_NOW3, server_onupdate=_NOW3
    )

    __table_args__ = (
        Index("ix_drive_sync_logs_conn_started", "connection_id", "started_at"),
        Index("ix_drive_sync_logs_case_started", "case_id", "started_at"),
    )
