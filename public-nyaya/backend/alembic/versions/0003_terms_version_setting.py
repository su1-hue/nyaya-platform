"""Align system_settings T&C key with arch §8.8.2 (terms_current_version).

Revision ID: 0003
Revises: 0002
Create Date: 2027-01-01

Phase 0 seeded a stand-in key ``tc_version`` (``1.0.0``). Arch §8.8.2 names
the canonical key ``terms_current_version`` with seed value ``2026.12.29-1``,
and registration (F1.2) reads that key. This migration drops the stand-in
row and inserts the canonical one. No application code has read
``tc_version`` yet, so the swap is lossless.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import context, op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if context.is_offline_mode():
        return  # seed rows are data, not schema (same convention as 0001)

    table = sa.table(
        "system_settings",
        sa.column("setting_key", sa.String),
        sa.column("value", sa.JSON),
        sa.column("value_type", sa.String),
        sa.column("description", sa.String),
    )
    op.execute("DELETE FROM system_settings WHERE setting_key = 'tc_version'")
    op.bulk_insert(
        table,
        [
            {
                "setting_key": "terms_current_version",
                "value": "2026.12.29-1",
                "value_type": "string",
                "description": "Current published T&C version (arch §8.8.2)",
            },
        ],
    )


def downgrade() -> None:
    if context.is_offline_mode():
        return

    table = sa.table(
        "system_settings",
        sa.column("setting_key", sa.String),
        sa.column("value", sa.JSON),
        sa.column("value_type", sa.String),
        sa.column("description", sa.String),
    )
    op.execute("DELETE FROM system_settings WHERE setting_key = 'terms_current_version'")
    op.bulk_insert(
        table,
        [
            {
                "setting_key": "tc_version",
                "value": "1.0.0",
                "value_type": "string",
                "description": "Current Terms & Conditions version",
            },
        ],
    )
