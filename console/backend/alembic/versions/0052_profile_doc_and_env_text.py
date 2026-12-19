"""参数唯一来源 DB 化：配置档基底文档表 + 下发快照的 .env 全文（2026-12-17）。

两件事：

- `cfg_profile_doc`：profile 的完整基底 YAML 文档与基底 `.env` 键值。运行时
  渲染基底改读这张表，盘上 `config/<profile>.yaml` / `<profile>.env` 降级为
  首次导入种子（`scripts/import_profile_docs.py`）。
- `cfg_agent_config_version.env_text`：下发的 `.env` 全文快照，与 `yaml_text`
  同生命周期（ack 标记复用 `yaml_hash` 的 "ack:" 前缀机制）。

Revision ID: 0052_profile_doc_and_env_text
Revises: 0051_backfill_backend_display
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op
from app.models.comments import comment_statements, drop_comment_statements

revision = "0052_profile_doc_and_env_text"
down_revision = "0051_backfill_backend_display"
branch_labels = None
depends_on = None


def _execute(statement: str) -> None:
    # 同 0045：在线容错，离线渲染同样输出 DO block，
    # 避免 init-postgresql.sql 在新库上引用后段才建的表而报错。
    wrapped = (
        "DO $comments$ BEGIN "
        + statement
        + "; EXCEPTION WHEN undefined_table OR undefined_column THEN NULL; END $comments$"
    )
    op.execute(sa.text(wrapped))


def upgrade() -> None:
    # ── 下发快照加 .env 全文 ──────────────────────────────────────────
    # server_default="" 让存量行无需回填即满足 NOT NULL：旧版本没有 env 绑定
    # 参数，agent 端把空串视为「本次不下发 .env」。
    op.add_column(
        "cfg_agent_config_version",
        sa.Column("env_text", sa.Text(), server_default="", nullable=False),
    )

    # ── 配置档基底文档 ────────────────────────────────────────────────
    op.create_table(
        "cfg_profile_doc",
        # 配置档名（= 原 config/<profile>.yaml 的文件名主干）
        sa.Column("profile", sa.String(64), primary_key=True),
        # 基底 YAML 文档全文（已解析的映射）
        sa.Column("document", sa.JSON(), server_default="{}", nullable=False),
        # 基底 .env 键值（解析后的 {NAME: value}）
        sa.Column("env", sa.JSON(), server_default="{}", nullable=False),
        # 导入来源路径（审计与排障线索）
        sa.Column("source", sa.String(255), server_default="", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    for statement in comment_statements(op.get_context().dialect.name):
        _execute(statement)


def downgrade() -> None:
    for statement in drop_comment_statements(op.get_context().dialect.name):
        _execute(statement)

    op.drop_table("cfg_profile_doc")
    op.drop_column("cfg_agent_config_version", "env_text")
