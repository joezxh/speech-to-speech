"""每台机器的引擎快照表。

Revision ID: 0028_pipeline_engine_snapshot
Revises: 0027_service_registry
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0028_pipeline_engine_snapshot"
down_revision = "0027_service_registry"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pipeline_engine_snapshot",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("machine_id", sa.String(64), nullable=False),
        sa.Column("pipeline_version", sa.String(64), nullable=False, server_default=""),
        sa.Column("generated_at", sa.String(40), nullable=False, server_default=""),
        sa.Column("digest", sa.String(64), nullable=False, server_default=""),
        sa.Column("catalog", sa.JSON(), nullable=False),
        sa.Column("graph", sa.JSON(), nullable=False),
        sa.Column("engine_info", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("machine_id", name="uq_pipeline_snapshot_machine"),
    )


def downgrade() -> None:
    op.drop_table("pipeline_engine_snapshot")
