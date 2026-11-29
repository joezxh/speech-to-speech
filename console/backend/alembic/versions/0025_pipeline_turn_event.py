"""pipeline_turn_event: archived realtime turn frames (M5, §6.3).

Revision ID: 0025_pipeline_turn_event
Revises: 0024_pipeline_draft
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0025_pipeline_turn_event"
down_revision = "0024_pipeline_draft"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pipeline_turn_event",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("instance_id", sa.String(64), nullable=False, index=True),
        sa.Column("conn_id", sa.String(96), nullable=False, index=True),
        sa.Column("unit", sa.Integer(), nullable=True),
        sa.Column("seq", sa.BigInteger(), nullable=False, index=True),
        sa.Column("ts_mono_ms", sa.BigInteger(), nullable=True),
        sa.Column("ts_wall_ms", sa.BigInteger(), nullable=True),
        sa.Column("turn_id", sa.String(96), nullable=True, index=True),
        sa.Column("rev", sa.Integer(), nullable=True),
        sa.Column("node_id", sa.String(64), nullable=True),
        sa.Column("response_key", sa.String(96), nullable=True, index=True),
        sa.Column("kind", sa.String(48), nullable=False, index=True),
        sa.Column("reason", sa.String(128), nullable=True),
        sa.Column("detail", sa.JSON(), nullable=True),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )


def downgrade() -> None:
    op.drop_table("pipeline_turn_event")
