"""刷新中文 COMMENT：补齐 mdl_provider 注释并修正 meta_catalog 两处含引号文案。

Revision ID: 0049_refresh_comments
Revises: 0048_pipe_model_status

mdl_provider 自 0042 建表后一直未进 comments.py 注册表（守卫测试
test_every_table_and_column_has_a_chinese_comment 要求全量覆盖）；
meta_catalog_entry/console_entry 的 name 与 source_priority 文案原先含单引号，
违反守卫且依赖 _literal 转义，本次一并改为无引号表述。
全量刷新（同 0031/0045/0047 模式），幂等可重复执行。
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op
from app.models.comments import comment_statements, drop_comment_statements

revision = "0049_refresh_comments"
down_revision = "0048_pipe_model_status"
branch_labels = None
depends_on = None


def _execute(statement: str) -> None:
    # 同 0007：在线容错，离线渲染同样输出 DO block，
    # 避免 init-postgresql.sql 在新库上引用未建表而报错。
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