"""为 0044_meta_catalog 两张新表及全部存量表刷新中文注释。

Revision ID: 0045_refresh_comments_0044
Revises: 0044_meta_catalog

这是 0031_refresh_comments 的同形态重复。comments.py 是中文注释的
单一事实源，本次把追加的 meta_catalog_entry / meta_catalog_console_entry
以及此前存量全部刷一遍，幂等。SQLite 不支持 COMMENT ON，本迁移在 SQLite 上
为 no-op。
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op
from app.models.comments import comment_statements, drop_comment_statements

revision = "0045_refresh_comments_0044"
down_revision = "0044_meta_catalog"
branch_labels = None
depends_on = None


def _execute(statement: str) -> None:
    if op.get_context().as_sql:
        op.execute(sa.text(statement))
        return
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
