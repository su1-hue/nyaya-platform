"""baseline: system_settings table + launch seeds

Revision ID: 0001
Revises:
Create Date: 2026-12-31

Seeds (arch §37.1, §35.1):
- case_number_prefix = '91'  (CD-1 working default)
- drive_folder_template = LegalLib tree (arch §9.4)
- recommendation_weights_v1 (arch §13.4)
- tc_version = '1.0.0'
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import context, op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "system_settings",
        sa.Column("setting_key", sa.String(length=128), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("value_type", sa.String(length=32), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "updated_at",
            mysql.DATETIME(fsp=6),
            server_default=sa.text("CURRENT_TIMESTAMP(6)"),
            nullable=False,
        ),
        sa.Column("updated_by", sa.String(length=64), nullable=True),
        sa.PrimaryKeyConstraint("setting_key", name="pk_system_settings"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )

    drive_folder_template = {
        "root": "LegalLib",
        "case_root": "10_Cases",
        "case_slots": [
            "10_Original_Documents",
            "20_Conversations",
            "30_Images",
            "40_Videos",
            "50_Legal_Reports",
            "60_AI_Summaries",
            "70_Court_Documents",
            "80_Final_Reports",
        ],
        "other_roots": ["20_Profile_Documents", "30_Additional_Evidence", "40_Exports"],
    }
    recommendation_weights_v1 = {
        "geo": 0.35,
        "specialisation": 0.25,
        "verification": 0.15,
        "completeness": 0.15,
        "availability": 0.10,
    }

    # Seeds are data, not schema: skip in offline (--sql) mode, where JSON
    # literals cannot be rendered. Online runs (CI, deploy) always seed.
    if context.is_offline_mode():
        return

    table = sa.table(
        "system_settings",
        sa.column("setting_key", sa.String),
        sa.column("value", sa.JSON),
        sa.column("value_type", sa.String),
        sa.column("description", sa.String),
    )
    op.bulk_insert(
        table,
        [
            {
                "setting_key": "case_number_prefix",
                "value": "91",
                "value_type": "string",
                "description": "Case-number prefix (CD-1); affects new cases only",
            },
            {
                "setting_key": "drive_folder_template",
                "value": drive_folder_template,
                "value_type": "json",
                "description": "LegalLib Drive tree template (arch §9.4)",
            },
            {
                "setting_key": "recommendation_weights_v1",
                "value": recommendation_weights_v1,
                "value_type": "json",
                "description": "Lawyer discovery composite-score weights v1 (arch §13.4)",
            },
            {
                "setting_key": "tc_version",
                "value": "1.0.0",
                "value_type": "string",
                "description": "Current Terms & Conditions version",
            },
        ],
    )


def downgrade() -> None:
    op.drop_table("system_settings")
