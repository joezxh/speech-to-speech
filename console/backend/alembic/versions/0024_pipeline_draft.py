"""pipeline_draft: full-document v2 draft with revision optimistic lock (M3, R3).

Revision ID: 0024_pipeline_draft
Revises: 0023_front_settings
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0024_pipeline_draft"
down_revision = "0023_front_settings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pipeline_draft",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("profile", sa.String(64), nullable=False),
        sa.Column("base_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("document", sa.JSON(), nullable=False),
        sa.Column("updated_by", sa.String(64), server_default="", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("profile", name="uq_pipeline_draft_profile"),
    )


def downgrade() -> None:
    op.drop_table("pipeline_draft")
