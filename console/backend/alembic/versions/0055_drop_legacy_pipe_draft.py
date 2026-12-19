"""删除已退役的 pipe_draft 物理表。

运行时读写自 0036 起已迁移到 pipe_pipeline(is_template=false)；该表仅残留历史空壳。
downgrade 只重建空表结构，不恢复历史数据（数据需从备份按表恢复）。

Revision ID: 0055_drop_legacy_pipe_draft
Revises: 0054_model_capability_metadata
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0055_drop_legacy_pipe_draft"
down_revision = "0054_model_capability_metadata"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS pipe_draft")


def downgrade() -> None:
    op.create_table(
        "pipe_draft",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("profile", sa.String(length=64), nullable=False),
        sa.Column("base_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("document", sa.JSON(), nullable=False),
        sa.Column("patch", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("updated_by", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("profile", name="uq_pipeline_draft_profile"),
    )
