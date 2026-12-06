"""管线模板关联映射表与场景列（模板工作台，2026-12-03）。

- pipe_pipeline_model：模板阶段块与模型卡片绑定（params 为文档 settings 镜像，
  recommended 为推荐参数快照），unique(pipeline_id, block_id)。
- pipe_pipeline_service：模板与注册服务绑定（target=@process/块/节点），
  unique(pipeline_id, target)。
- pipe_pipeline 加 scene 列（模板场景标签，可空）。

Revision ID: 0040_pipe_bindings
Revises: 0039_drop_cfg_version
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0040_pipe_bindings"
down_revision = "0039_drop_cfg_version"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pipe_pipeline_model",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("pipeline_id", sa.Integer(), nullable=False),
        sa.Column("block_id", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False, server_default=""),
        sa.Column("backend_name", sa.String(128), nullable=False, server_default=""),
        sa.Column("model_id", sa.String(128), nullable=True),
        sa.Column("params", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("recommended", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(
            ["pipeline_id"],
            ["pipe_pipeline.id"],
            name="fk_pipe_pipeline_model_pipeline_id_pipe_pipeline",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["model_id"],
            ["mdl_card.model_id"],
            name="fk_pipe_pipeline_model_model_id_mdl_card",
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint("pipeline_id", "block_id", name="uq_pipe_pipeline_model_block"),
    )
    op.create_table(
        "pipe_pipeline_service",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("pipeline_id", sa.Integer(), nullable=False),
        sa.Column("target", sa.String(128), nullable=False),
        sa.Column("service_id", sa.String(128), nullable=True),
        sa.Column("params", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("recommended", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(
            ["pipeline_id"],
            ["pipe_pipeline.id"],
            name="fk_pipe_pipeline_service_pipeline_id_pipe_pipeline",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["service_id"],
            ["mdl_service.service_id"],
            name="fk_pipe_pipeline_service_service_id_mdl_service",
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint("pipeline_id", "target", name="uq_pipe_pipeline_service_target"),
    )
    op.add_column("pipe_pipeline", sa.Column("scene", sa.String(32), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("pipe_pipeline") as batch_op:
            batch_op.drop_column("scene")
    else:
        op.drop_column("pipe_pipeline", "scene")
    op.drop_table("pipe_pipeline_service")
    op.drop_table("pipe_pipeline_model")
