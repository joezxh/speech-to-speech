"""为 0046 新增的三列刷新中文注释。

Revision ID: 0047_refresh_comments_0046
Revises: 0046_meta_catalog_crud
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op
from app.models.comments import comment_statements, drop_comment_statements

revision = "0047_refresh_comments_0046"
down_revision = "0046_meta_catalog_crud"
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
