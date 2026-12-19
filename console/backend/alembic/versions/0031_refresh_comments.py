"""刷新全库表/字段中文注释（0030 重命名后补刷）。

Revision ID: 0031_refresh_comments
Revises: 0030_normalize_schema

0030 把 42 张旧表重命名为模块前缀新名，并合并了 param_draft / model_report
两张表。PostgreSQL 的 COMMENT ON 跟随表对象，重命名后旧注释仍在，但新合并
字段（pipe_draft.patch / pipe_engine_snapshot.payload_digest 等）没有注释。
本迁移用 app/models/comments.py 这一事实源对当前库全量重刷，幂等。
SQLite 不支持 COMMENT ON，本迁移为 no-op。
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op
from app.models.comments import comment_statements, drop_comment_statements

revision = "0031_refresh_comments"
down_revision = "0030_normalize_schema"
branch_labels = None
depends_on = None


def _execute(statement: str) -> None:
    # 离线渲染同样输出 DO block：文案覆盖全库注册表，含链上后段才建的表；
    # 裸 COMMENT 会让离线 init-postgresql.sql 在新库上报错，DO block 两者通吃。
    wrapped = (
        "DO $comments$ BEGIN "
        + statement
        + "; EXCEPTION WHEN undefined_table OR undefined_column THEN NULL; END $comments$"
    )
    op.execute(sa.text(wrapped))


def upgrade() -> None:
    for statement in comment_statements(op.get_context().dialect.name):
        _execute(statement)


def downgrade() -> None:
    for statement in drop_comment_statements(op.get_context().dialect.name):
        _execute(statement)
