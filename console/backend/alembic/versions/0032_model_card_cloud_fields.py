"""模型卡片增加云端/本地标识与可用模型名列表。

Revision ID: 0032_model_card_cloud_fields
Revises: 0031_refresh_comments

`deployment` 区分本地权重与云端 API 调用；`model_names` 以分号分隔字符串
保存第三方后端的可用模型名，来源是官网模型清单，供 pipeline 配置时选取。
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0032_model_card_cloud_fields"
down_revision = "0031_refresh_comments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "mdl_card",
        sa.Column("model_names", sa.String(length=2048), nullable=False, server_default=""),
    )
    op.add_column(
        "mdl_card",
        sa.Column("deployment", sa.String(length=16), nullable=False, server_default="local"),
    )
    if op.get_context().dialect.name == "postgresql":
        op.execute(
            sa.text(
                'COMMENT ON COLUMN "mdl_card"."model_names" IS '
                "'云端模型可用名列表，分号分隔，取自官网模型清单'"
            )
        )
        op.execute(
            sa.text(
                'COMMENT ON COLUMN "mdl_card"."deployment" IS '
                "'模型部署形态：local 本地权重或 cloud 云端 API'"
            )
        )


def downgrade() -> None:
    op.drop_column("mdl_card", "deployment")
    op.drop_column("mdl_card", "model_names")
