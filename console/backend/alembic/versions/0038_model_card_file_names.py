"""模型卡片增加本地权重文件名别名，供机器页把运行模型对应到注册模型名。

Revision ID: 0038_model_card_file_names
Revises: 0037_pipe_pipeline_updated_by

`model_file_names` 以分号分隔，来源为 pipeline 模型卡的 modelFileNames；
与 `model_names`（云端 API 可用名）语义分离。
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0038_model_card_file_names"
down_revision = "0037_pipe_pipeline_updated_by"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "mdl_card",
        sa.Column("model_file_names", sa.String(length=512), nullable=False, server_default=""),
    )
    if op.get_context().dialect.name == "postgresql":
        op.execute(
            sa.text(
                'COMMENT ON COLUMN "mdl_card"."model_file_names" IS '
                "'本地权重目录或文件名别名列表，分号分隔，用于对应运行中的模型'"
            )
        )


def downgrade() -> None:
    op.drop_column("mdl_card", "model_file_names")
