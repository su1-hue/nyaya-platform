"""Identity & user domain models (arch §8.1.1–8.1.7, §8.8.1).

Launch tables: users, user_profiles, user_roles, user_sessions, user_consents,
email_verifications, deletion_requests, audit_logs.
``auth_identities`` is [E] — deliberately not created at launch (G-7).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Date, Enum, ForeignKey, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import DT3, BigIntUnsigned

_NOW3 = text("CURRENT_TIMESTAMP(3)")


class User(Base):
    """One row per human identity (citizen, lawyer, admin) — arch §8.1.1."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True, autoincrement=True)
    logical_code: Mapped[str] = mapped_column(String(16), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(512), nullable=True)
    role: Mapped[str] = mapped_column(
        Enum("citizen", "lawyer", "admin", name="users_role"),
        nullable=False,
        default="citizen",
    )
    segment: Mapped[str] = mapped_column(
        Enum("citizen", "firm", name="users_segment"), nullable=False, default="citizen"
    )
    status: Mapped[str] = mapped_column(
        Enum("active", "suspended", "deleted", "invited", name="users_status"),
        nullable=False,
        default="active",
    )
    locale: Mapped[str] = mapped_column(String(5), nullable=False, default="en")
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DT3, nullable=False, server_default=_NOW3)
    updated_at: Mapped[datetime] = mapped_column(
        DT3, nullable=False, server_default=_NOW3, server_onupdate=_NOW3
    )


class UserProfile(Base):
    """Display/contact profile, separated from identity — arch §8.1.2."""

    __tablename__ = "user_profiles"

    user_id: Mapped[int] = mapped_column(
        BigIntUnsigned, ForeignKey("users.id"), primary_key=True
    )
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    phone_verified_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    preferred_language: Mapped[str] = mapped_column(String(5), nullable=False, default="en")
    home_state_id: Mapped[int | None] = mapped_column(
        BigIntUnsigned, ForeignKey("states.id"), nullable=True
    )
    home_city_id: Mapped[int | None] = mapped_column(
        BigIntUnsigned, ForeignKey("cities.id"), nullable=True
    )
    avatar_drive_file_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_minor_guardian_consent: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    created_at: Mapped[datetime] = mapped_column(DT3, nullable=False, server_default=_NOW3)
    updated_at: Mapped[datetime] = mapped_column(
        DT3, nullable=False, server_default=_NOW3, server_onupdate=_NOW3
    )


class UserRole(Base):
    """Fine-grained grants beyond users.role (admin sub-roles, lawyer flags) — §8.1.3."""

    __tablename__ = "user_roles"

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigIntUnsigned, ForeignKey("users.id"), nullable=False
    )
    role_code: Mapped[str] = mapped_column(String(32), nullable=False)
    granted_by: Mapped[int | None] = mapped_column(
        BigIntUnsigned, ForeignKey("users.id"), nullable=True
    )
    granted_at: Mapped[datetime] = mapped_column(DT3, nullable=False, server_default=_NOW3)
    revoked_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)


class UserSession(Base):
    """Server-side session record backing the nl_session cookie — arch §8.1.4."""

    __tablename__ = "user_sessions"

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigIntUnsigned, ForeignKey("users.id"), nullable=False
    )
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    device_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DT3, nullable=False, server_default=_NOW3)
    last_seen_at: Mapped[datetime] = mapped_column(DT3, nullable=False, server_default=_NOW3)
    expires_at: Mapped[datetime] = mapped_column(DT3, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)


class UserConsent(Base):
    """Append-only consent ledger — arch §8.1.5, §22.6 (M-13).

    Withdrawal writes a NEW row (consented=0); rows are never mutated.
    """

    __tablename__ = "user_consents"

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigIntUnsigned, ForeignKey("users.id"), nullable=False
    )
    terms_version: Mapped[str] = mapped_column(String(16), nullable=False)
    purpose: Mapped[str] = mapped_column(
        Enum(
            "platform_terms",
            "ai_processing",
            "drive_access",
            "lawyer_contact",
            "marketing",
            name="user_consents_purpose",
        ),
        nullable=False,
    )
    consented: Mapped[bool] = mapped_column(Boolean, nullable=False)
    consented_at: Mapped[datetime] = mapped_column(DT3, nullable=False)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)
    channel: Mapped[str] = mapped_column(
        Enum("checkbox", "screen", "email", name="user_consents_channel"),
        nullable=False,
        default="checkbox",
    )
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    terms_snapshot_url: Mapped[str | None] = mapped_column(String(512), nullable=True)


class EmailVerification(Base):
    """Single-use email tokens (verify / reset / invite / mfa_setup) — arch §8.1.6.

    Only the SHA-256 hash of the emailed token is stored.
    """

    __tablename__ = "email_verifications"

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigIntUnsigned, ForeignKey("users.id"), nullable=False
    )
    purpose: Mapped[str] = mapped_column(
        Enum(
            "verify_email",
            "password_reset",
            "invite",
            "mfa_setup",
            name="email_verifications_purpose",
        ),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DT3, nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)
    attempts: Mapped[int] = mapped_column(default=0, nullable=False)


class DeletionRequest(Base):
    """DPDP deletion workflow — arch §8.1.7, §22.7."""

    __tablename__ = "deletion_requests"

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigIntUnsigned, ForeignKey("users.id"), nullable=False
    )
    requested_at: Mapped[datetime] = mapped_column(DT3, nullable=False, server_default=_NOW3)
    verified_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)
    status: Mapped[str] = mapped_column(
        Enum(
            "pending",
            "verified",
            "grace",
            "purging",
            "completed",
            "cancelled",
            name="deletion_requests_status",
        ),
        nullable=False,
        default="pending",
    )
    grace_end_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)
    purged_at: Mapped[datetime | None] = mapped_column(DT3, nullable=True)
    scope: Mapped[str] = mapped_column(
        Enum(
            "account_and_data",
            "ai_outputs_only",
            name="deletion_requests_scope",
        ),
        nullable=False,
        default="account_and_data",
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class AuditLog(Base):
    """Append-only accountability spine — arch §8.8.1.

    The app only ever INSERTs here; UPDATE/DELETE are withheld from the app
    DB user at deploy time (§7.11). ``case_id`` is denormalized (no FK yet —
    the ``cases`` table arrives in Phase 3).
    """

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(BigIntUnsigned, primary_key=True, autoincrement=True)
    actor_type: Mapped[str] = mapped_column(
        Enum("user", "admin", "system", "webhook", "worker", name="audit_logs_actor_type"),
        nullable=False,
    )
    actor_id: Mapped[int | None] = mapped_column(BigIntUnsigned, nullable=True)
    actor_ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    target_kind: Mapped[str | None] = mapped_column(String(32), nullable=True)
    target_id: Mapped[int | None] = mapped_column(BigIntUnsigned, nullable=True)
    case_id: Mapped[int | None] = mapped_column(BigIntUnsigned, nullable=True)
    before_state: Mapped[Any | None] = mapped_column(JSON, nullable=True)
    after_state: Mapped[Any | None] = mapped_column(JSON, nullable=True)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DT3, nullable=False, server_default=_NOW3)
