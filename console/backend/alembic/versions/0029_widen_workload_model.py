"""拓宽 param_machine_workload.model 到 varchar(512)。

机器测试会从 pipeline 生效配置拼接节点模型名（多个模型以 ' · ' 相连），
varchar(128) 会被静默截断；同步放宽 ORM / Pydantic 与采集侧截断上限。

Revision ID: 0029_widen_workload_model
Revises: 0028_pipeline_engine_snapshot
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0029_widen_workload_model"
down_revision = "0028_pipeline_engine_snapshot"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # copy_from lets `alembic upgrade head --sql` render SQLite offline without
    # reflecting a live table (offline mode has no connection to reflect from).
    copy_from = sa.Table(
        "param_machine_workload",
        sa.MetaData(),
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("machine_id", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False, server_default="pipeline"),
        sa.Column("engine", sa.String(64), nullable=False, server_default=""),
        sa.Column("model", sa.String(128), nullable=False, server_default=""),
        sa.Column("port", sa.Integer(), nullable=True),
        sa.Column("listen_addr", sa.String(64), nullable=False, server_default=""),
        sa.Column("public_addr", sa.String(64), nullable=False, server_default=""),
        sa.Column("vram_gb", sa.Float(), nullable=True),
        sa.Column("health_path", sa.String(255), nullable=False, server_default=""),
        sa.Column("health_interval_s", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("note", sa.String(255), nullable=False, server_default=""),
        sa.Column("params_json", sa.JSON(), nullable=False),
        sa.Column("state", sa.String(16), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    with op.batch_alter_table("param_machine_workload", copy_from=copy_from) as batch:
        batch.alter_column(
            "model",
            existing_type=sa.String(128),
            type_=sa.String(512),
            existing_nullable=False,
        )


def downgrade() -> None:
    # 注意：若已写入超过 128 字符的模型名，降级会在严格数据库上失败。
    with op.batch_alter_table("param_machine_workload") as batch:
        batch.alter_column(
            "model",
            existing_type=sa.String(512),
            type_=sa.String(128),
            existing_nullable=False,
        )
