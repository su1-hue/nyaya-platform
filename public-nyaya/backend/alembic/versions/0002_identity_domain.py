"""identity domain + gazetteer (arch §8.1, §8.5.1–8.5.4, §8.8.1)

Revision ID: 0002
Revises: 0001
Create Date: 2027-01-01

Creates (F1.1):
- gazetteer: states, districts, cities, localities
  (SPATIAL + FULLTEXT indexes; WGS84 POINT SRID 4326)
- identity: users, user_profiles, user_roles, user_sessions,
  user_consents, email_verifications, deletion_requests, audit_logs

Notes:
- ``auth_identities`` is [E] and deliberately NOT created at launch (G-7).
- ``audit_logs.case_id`` is indexed but has no FK: the ``cases`` table lands
  in Phase 3; the column stays denormalized per arch §8.8.1.
- centroid_point is NOT NULL on states/districts: MySQL forbids SPATIAL
  indexes on nullable columns (engine-forced deviation from §8.5's "YES").
- system_settings is converted to utf8mb4_0900_ai_ci to match the §8.0
  convention (0001 shipped with utf8mb4_unicode_ci).
- Seeds (online mode only): 37 states (28 + 8 UTs + France), 38 TN districts,
  38 principal cities, 32 Chennai localities.
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import context, op
from app.db.types import Point4326

revision = "0002"
down_revision = "0001"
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
    # Align 0001's table with the §8.0 collate convention.
    op.execute(
        f"ALTER TABLE system_settings CONVERT TO CHARACTER SET {CHARSET} COLLATE {COLLATE}"
    )

    # ------------------------------------------------------------------
    # Gazetteer (arch §8.5.1–8.5.4)
    # ------------------------------------------------------------------
    op.create_table(
        "states",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("iso_code", sa.String(length=8), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("centroid_point", Point4326(), nullable=False),
        sa.Column("is_active", mysql.TINYINT(display_width=1), server_default="1", nullable=False),
        *_ts_cols(),
        sa.PrimaryKeyConstraint("id", name="pk_states"),
        sa.UniqueConstraint("iso_code", name="uq_states_iso_code"),
        mysql_charset=CHARSET,
        mysql_collate=COLLATE,
    )
    op.create_index("sp_states_centroid", "states", ["centroid_point"], mysql_prefix="SPATIAL")

    op.create_table(
        "districts",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("state_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("centroid_point", Point4326(), nullable=False),
        sa.Column("is_active", mysql.TINYINT(display_width=1), server_default="1", nullable=False),
        *_ts_cols(),
        sa.PrimaryKeyConstraint("id", name="pk_districts"),
        sa.ForeignKeyConstraint(["state_id"], ["states.id"], name="fk_districts_state_id_states"),
        sa.UniqueConstraint("state_id", "name", name="uq_districts_state_name"),
        mysql_charset=CHARSET,
        mysql_collate=COLLATE,
    )
    op.create_index(
        "sp_districts_centroid", "districts", ["centroid_point"], mysql_prefix="SPATIAL"
    )

    op.create_table(
        "cities",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("district_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("centroid_point", Point4326(), nullable=False),
        sa.Column("population_band", sa.String(length=8), nullable=True),
        sa.Column("is_active", mysql.TINYINT(display_width=1), server_default="1", nullable=False),
        *_ts_cols(),
        sa.PrimaryKeyConstraint("id", name="pk_cities"),
        sa.ForeignKeyConstraint(
            ["district_id"], ["districts.id"], name="fk_cities_district_id_districts"
        ),
        sa.UniqueConstraint("district_id", "name", name="uq_cities_district_name"),
        mysql_charset=CHARSET,
        mysql_collate=COLLATE,
    )
    op.create_index("sp_cities_centroid", "cities", ["centroid_point"], mysql_prefix="SPATIAL")
    op.create_index("ft_cities_name", "cities", ["name"], mysql_prefix="FULLTEXT")

    op.create_table(
        "localities",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("city_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("centroid_point", Point4326(), nullable=False),
        sa.Column("geocode_source", sa.String(length=32), nullable=True),
        sa.Column("is_active", mysql.TINYINT(display_width=1), server_default="1", nullable=False),
        *_ts_cols(),
        sa.PrimaryKeyConstraint("id", name="pk_localities"),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], name="fk_localities_city_id_cities"),
        sa.UniqueConstraint("city_id", "name", name="uq_localities_city_name"),
        mysql_charset=CHARSET,
        mysql_collate=COLLATE,
    )
    op.create_index(
        "sp_localities_centroid", "localities", ["centroid_point"], mysql_prefix="SPATIAL"
    )
    op.create_index("ft_localities_name", "localities", ["name"], mysql_prefix="FULLTEXT")

    # ------------------------------------------------------------------
    # Identity (arch §8.1.1–8.1.7, §8.8.1)
    # ------------------------------------------------------------------
    op.create_table(
        "users",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("logical_code", sa.String(length=16), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("email_verified_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column("password_hash", sa.String(length=512), nullable=True),
        sa.Column(
            "role",
            mysql.ENUM("citizen", "lawyer", "admin", name="users_role"),
            server_default="citizen",
            nullable=False,
        ),
        sa.Column(
            "segment",
            mysql.ENUM("citizen", "firm", name="users_segment"),
            server_default="citizen",
            nullable=False,
        ),
        sa.Column(
            "status",
            mysql.ENUM("active", "suspended", "deleted", "invited", name="users_status"),
            server_default="active",
            nullable=False,
        ),
        sa.Column("locale", sa.String(length=5), nullable=True),
        sa.Column(
            "mfa_enabled", mysql.TINYINT(display_width=1), server_default="0", nullable=False
        ),
        sa.Column("last_login_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column("deleted_at", mysql.DATETIME(fsp=3), nullable=True),
        *_ts_cols(),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("logical_code", name="uq_users_logical_code"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.Index("ix_users_role_status", "role", "status"),
        sa.Index("ix_users_segment_status", "segment", "status"),
        mysql_charset=CHARSET,
        mysql_collate=COLLATE,
    )

    op.create_table(
        "user_profiles",
        sa.Column("user_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column("phone_verified_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("preferred_language", sa.String(length=5), nullable=True),
        sa.Column("home_state_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("home_city_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("avatar_drive_file_id", sa.String(length=64), nullable=True),
        sa.Column("bio", sa.Text(), nullable=True),
        sa.Column(
            "is_minor_guardian_consent",
            mysql.TINYINT(display_width=1),
            server_default="0",
            nullable=False,
        ),
        *_ts_cols(),
        sa.PrimaryKeyConstraint("user_id", name="pk_user_profiles"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_user_profiles_user_id_users"),
        sa.ForeignKeyConstraint(
            ["home_state_id"], ["states.id"], name="fk_user_profiles_home_state_id_states"
        ),
        sa.ForeignKeyConstraint(
            ["home_city_id"], ["cities.id"], name="fk_user_profiles_home_city_id_cities"
        ),
        mysql_charset=CHARSET,
        mysql_collate=COLLATE,
    )

    op.create_table(
        "user_roles",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("user_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("role_code", sa.String(length=32), nullable=False),
        sa.Column("granted_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("granted_at", mysql.DATETIME(fsp=3), server_default=NOW3, nullable=False),
        sa.Column("revoked_at", mysql.DATETIME(fsp=3), nullable=True),
        *_ts_cols(),
        sa.PrimaryKeyConstraint("id", name="pk_user_roles"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_user_roles_user_id_users"),
        sa.ForeignKeyConstraint(
            ["granted_by"], ["users.id"], name="fk_user_roles_granted_by_users"
        ),
        sa.UniqueConstraint(
            "user_id", "role_code", "granted_at", name="uq_user_roles_user_role_granted"
        ),
        sa.Index("ix_user_roles_role_code", "role_code"),
        sa.Index("ix_user_roles_user_revoked", "user_id", "revoked_at"),
        mysql_charset=CHARSET,
        mysql_collate=COLLATE,
    )

    op.create_table(
        "user_sessions",
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("user_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("ip_hash", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("device_label", sa.String(length=64), nullable=True),
        sa.Column("created_at", mysql.DATETIME(fsp=3), server_default=NOW3, nullable=False),
        sa.Column("last_seen_at", mysql.DATETIME(fsp=3), server_default=NOW3, nullable=False),
        sa.Column("expires_at", mysql.DATETIME(fsp=3), nullable=False),
        sa.Column("revoked_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.PrimaryKeyConstraint("session_id", name="pk_user_sessions"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_user_sessions_user_id_users"),
        sa.Index("ix_user_sessions_user_expires", "user_id", "expires_at"),
        sa.Index("ix_user_sessions_expires", "expires_at"),
        mysql_charset=CHARSET,
        mysql_collate=COLLATE,
    )

    op.create_table(
        "user_consents",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("user_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("terms_version", sa.String(length=16), nullable=False),
        sa.Column(
            "purpose",
            mysql.ENUM(
                "platform_terms",
                "ai_processing",
                "drive_access",
                "lawyer_contact",
                "marketing",
                name="user_consents_purpose",
            ),
            nullable=False,
        ),
        sa.Column("consented", mysql.TINYINT(display_width=1), nullable=False),
        sa.Column("consented_at", mysql.DATETIME(fsp=3), server_default=NOW3, nullable=False),
        sa.Column("withdrawn_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column(
            "channel",
            mysql.ENUM("checkbox", "screen", "email", name="user_consents_channel"),
            nullable=False,
        ),
        sa.Column("ip_hash", sa.String(length=64), nullable=True),
        sa.Column("terms_snapshot_url", sa.String(length=512), nullable=True),
        *_ts_cols(),
        sa.PrimaryKeyConstraint("id", name="pk_user_consents"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_user_consents_user_id_users"),
        sa.UniqueConstraint(
            "user_id", "terms_version", "purpose", "consented_at", name="uq_user_consents_row"
        ),
        sa.Index("ix_user_consents_user_purpose", "user_id", "purpose", "consented"),
        mysql_charset=CHARSET,
        mysql_collate=COLLATE,
    )

    op.create_table(
        "email_verifications",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("user_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column(
            "purpose",
            mysql.ENUM(
                "verify_email",
                "password_reset",
                "invite",
                "mfa_setup",
                name="email_verifications_purpose",
            ),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", mysql.DATETIME(fsp=3), nullable=False),
        sa.Column("consumed_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column("attempts", mysql.TINYINT(display_width=1), server_default="0", nullable=False),
        *_ts_cols(),
        sa.PrimaryKeyConstraint("id", name="pk_email_verifications"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_email_verifications_user_id_users"
        ),
        sa.Index(
            "ix_email_verifications_user_purpose_consumed", "user_id", "purpose", "consumed_at"
        ),
        mysql_charset=CHARSET,
        mysql_collate=COLLATE,
    )

    op.create_table(
        "deletion_requests",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("user_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("requested_at", mysql.DATETIME(fsp=3), server_default=NOW3, nullable=False),
        sa.Column("verified_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column(
            "status",
            mysql.ENUM(
                "pending", "verified", "grace", "purging", "completed", "cancelled",
                name="deletion_requests_status",
            ),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("grace_end_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column("purged_at", mysql.DATETIME(fsp=3), nullable=True),
        sa.Column(
            "scope",
            mysql.ENUM(
                "account_and_data", "ai_outputs_only", name="deletion_requests_scope"
            ),
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        *_ts_cols(),
        sa.PrimaryKeyConstraint("id", name="pk_deletion_requests"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_deletion_requests_user_id_users"
        ),
        sa.Index("ix_deletion_requests_status_grace", "status", "grace_end_at"),
        mysql_charset=CHARSET,
        mysql_collate=COLLATE,
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column(
            "actor_type",
            mysql.ENUM(
                "user", "admin", "system", "webhook", "worker", name="audit_logs_actor_type"
            ),
            nullable=False,
        ),
        sa.Column("actor_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("actor_ip_hash", sa.String(length=64), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("target_kind", sa.String(length=32), nullable=True),
        sa.Column("target_id", mysql.BIGINT(unsigned=True), nullable=True),
        # No FK: `cases` arrives in Phase 3 (arch §8.8.1 keeps it denormalized).
        sa.Column("case_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("before_state", sa.JSON(), nullable=True),
        sa.Column("after_state", sa.JSON(), nullable=True),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("occurred_at", mysql.DATETIME(fsp=3), server_default=NOW3, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_audit_logs"),
        sa.Index("ix_audit_logs_actor_occurred", "actor_id", sa.text("occurred_at DESC")),
        sa.Index(
            "ix_audit_logs_target_occurred",
            "target_kind",
            "target_id",
            sa.text("occurred_at DESC"),
        ),
        sa.Index("ix_audit_logs_action_occurred", "action", "occurred_at"),
        sa.Index("ix_audit_logs_case_occurred", "case_id", sa.text("occurred_at DESC")),
        mysql_charset=CHARSET,
        mysql_collate=COLLATE,
    )

    # ------------------------------------------------------------------
    # Gazetteer seed (arch §8.5) — online mode only: ST_GeomFromText() and
    # FK lookups cannot be rendered in offline (--sql) mode.
    # ------------------------------------------------------------------
    if context.is_offline_mode():
        return

    from app.seed.gazetteer import seed_gazetteer

    seed_gazetteer()


def downgrade() -> None:
    for table in (
        "audit_logs",
        "deletion_requests",
        "email_verifications",
        "user_consents",
        "user_sessions",
        "user_roles",
        "user_profiles",
        "users",
        "localities",
        "cities",
        "districts",
        "states",
    ):
        op.drop_table(table)
    op.execute(
        f"ALTER TABLE system_settings CONVERT TO CHARACTER SET {CHARSET} COLLATE utf8mb4_unicode_ci"
    )
