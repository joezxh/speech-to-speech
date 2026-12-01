"""模型卡片支持多类别（kinds）。

Revision ID: 0033_model_card_kinds
Revises: 0032_model_card_cloud_fields

`kind` 仍是 pipeline 上报的主类型，用于后端索引；`kinds` 保存控制台可编辑的
全部类别，一个模型可同时属于多个类别（例如文本 LLM + 视觉模型）。
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0033_model_card_kinds"
down_revision = "0032_model_card_cloud_fields"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "mdl_card",
        sa.Column("kinds", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )
    # 离线模式（alembic upgrade --sql，供 scripts/dump_schema_sql.py 渲染 init-*.sql）
    # 没有 mock 反射/行数据可用——存量行的 kinds 回填只对在线库有意义。
    if not op.get_context().as_sql:
        bind = op.get_bind()
        metadata = sa.MetaData()
        card_table = sa.Table("mdl_card", metadata, autoload_with=bind)
        rows = bind.execute(sa.text("select id, kind from mdl_card")).fetchall()
        for row in rows:
            bind.execute(
                card_table.update().where(card_table.c.id == row.id).values(kinds=[row.kind] if row.kind else [])
            )
    if op.get_context().dialect.name == "postgresql":
        op.execute(
            sa.text("COMMENT ON COLUMN \"mdl_card\".\"kinds\" IS '模型支持的全部类别，可多选；默认包含主类型 kind'")
        )


def downgrade() -> None:
    op.drop_column("mdl_card", "kinds")
