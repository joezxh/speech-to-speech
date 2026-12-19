"""pipe_pipeline_model 加环节连通状态列（设计 2026-12-12）。

vad/stt/llm/tts 四环节的连通性检测在控制台启动期执行，结果落库到
``status`` 列（online/offline）。存量行经 server_default 回填 offline
（未采集前视为未连通）；非四环节的行（如 voiceprint）由采集服务跳过，
不改写本列。

Revision ID: 0048_pipe_model_status
Revises: 0047_refresh_comments_0046
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op
from app.models.comments import comment_statements

revision = "0048_pipe_model_status"
down_revision = "0047_refresh_comments_0046"
branch_labels = None
depends_on = None

_COMMENT_TARGET = 'COMMENT ON COLUMN "pipe_pipeline_model"."status"'


def _execute(statement: str) -> None:
    # 同 0007 模式：在线容错，离线渲染同样输出 DO block。
    wrapped = (
        "DO $comments$ BEGIN "
        + statement
        + "; EXCEPTION WHEN undefined_table OR undefined_column THEN NULL; END $comments$"
    )
    op.execute(sa.text(wrapped))


def upgrade() -> None:
    # 普通 ADD COLUMN 即可：两种方言都原生支持带 DEFAULT 的加列；batch 重建
    # 需反射真实库，离线 --sql 渲染不可用（同 0041 的说明）。
    op.add_column(
        "pipe_pipeline_model",
        sa.Column("status", sa.String(16), nullable=False, server_default="offline"),
    )
    # 只落新列的注释（0047 模式）：COMMENT ON 幂等，离线渲染同样合法。
    for statement in comment_statements(op.get_context().dialect.name):
        if statement.startswith(_COMMENT_TARGET):
            _execute(statement)


def downgrade() -> None:
    with op.batch_alter_table("pipe_pipeline_model") as batch:
        batch.drop_column("status")