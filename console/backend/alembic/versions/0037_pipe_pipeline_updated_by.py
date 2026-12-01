"""pipe_pipeline 补 updated_by（草稿契约保真）。

原 pipe_draft 行带 updated_by（cfg_draft_service.read_draft 的 ``updatedBy`` 与
merge_pipe_draft 的末次编辑者都依赖它）。0036 建表时漏了该列，这里补上并
回填 created_by 同值。

Revision ID: 0037_pipe_pipeline_updated_by
Revises: 0036_pipe_pipeline_and_version_source
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0037_pipe_pipeline_updated_by"
down_revision = "0036_pipe_pipeline_and_version_source"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "pipe_pipeline",
        sa.Column("updated_by", sa.String(64), nullable=False, server_default=""),
    )
    op.execute("UPDATE pipe_pipeline SET updated_by = created_by")


def downgrade() -> None:
    op.drop_column("pipe_pipeline", "updated_by")
