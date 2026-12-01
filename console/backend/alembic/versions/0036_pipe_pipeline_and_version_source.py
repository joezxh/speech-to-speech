"""统一管线表 pipe_pipeline（设计 2026-12-01 §5.3）。

模板与非模板管线同表：
- 非模板行（is_template=false）：每 profile 一行，机器经 profile 回落链直接关联，
  从 pipe_draft 回填（原每 profile 草稿）；机器直接关联的管线天然不是模板。
- 模板行（is_template=true）：可命名的管线文档，profile 恒为空，仅作配置来源。
- template_id：非模板行的来源模板（可空），发布时透传到 cfg_version.source_template_id。
- cfg_version 加列：source_pipeline_id / source_template_id（溯源）+ spec_hash
  （发布时对 yaml.safe_load(yaml_text) 算 canonical-JSON sha256，供机器快照 drift 对比）。

Revision ID: 0036_pipe_pipeline_and_version_source
Revises: 0036_voice_model_id（同号支线收敛：voice 0036 与本迁移同源于 0035_drop_cfg_release，
为保持线性链，本迁移改挂 voice 0036 之后）
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0036_pipe_pipeline_and_version_source"
down_revision = "0036_voice_model_id"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pipe_pipeline",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("description", sa.String(500), nullable=True),
        sa.Column("is_template", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("template_id", sa.Integer(), nullable=True),
        sa.Column("profile", sa.String(64), nullable=True),
        sa.Column("schema_version", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("base_version", sa.Integer(), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("document", sa.JSON(), nullable=True),
        # 原 pipe_draft.patch（R4 扁平参数补丁）随行迁移，草稿端点契约不变。
        sa.Column("patch", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_by", sa.String(64), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("name", name="uq_pipe_pipeline_name"),
        sa.UniqueConstraint("profile", name="uq_pipe_pipeline_profile"),
    )
    op.add_column("cfg_version", sa.Column("source_pipeline_id", sa.Integer(), nullable=True))
    op.add_column("cfg_version", sa.Column("source_template_id", sa.Integer(), nullable=True))
    op.add_column("cfg_version", sa.Column("spec_hash", sa.String(64), nullable=True))

    # 回填：pipe_draft 每 profile 一行 → 非模板行（name=profile，updated_by→created_by）。
    pipe_pipeline = sa.table(
        "pipe_pipeline",
        sa.column("name"),
        sa.column("description"),
        sa.column("is_template"),
        sa.column("profile"),
        sa.column("schema_version"),
        sa.column("base_version"),
        sa.column("revision"),
        sa.column("document"),
        sa.column("patch"),
        sa.column("created_by"),
    )
    pipe_draft = sa.table(
        "pipe_draft",
        sa.column("profile"),
        sa.column("base_version"),
        sa.column("revision"),
        sa.column("schema_version"),
        sa.column("document"),
        sa.column("patch"),
        sa.column("updated_by"),
    )
    op.execute(
        pipe_pipeline.insert().from_select(
            [
                pipe_pipeline.c.name,
                pipe_pipeline.c.description,
                pipe_pipeline.c.is_template,
                pipe_pipeline.c.profile,
                pipe_pipeline.c.schema_version,
                pipe_pipeline.c.base_version,
                pipe_pipeline.c.revision,
                pipe_pipeline.c.document,
                pipe_pipeline.c.patch,
                pipe_pipeline.c.created_by,
            ],
            sa.select(
                pipe_draft.c.profile,
                pipe_draft.c.profile,
                sa.literal(False),
                pipe_draft.c.profile,
                pipe_draft.c.schema_version,
                pipe_draft.c.base_version,
                pipe_draft.c.revision,
                pipe_draft.c.document,
                pipe_draft.c.patch,
                pipe_draft.c.updated_by,
            ),
        )
    )


def downgrade() -> None:
    op.drop_column("cfg_version", "spec_hash")
    op.drop_column("cfg_version", "source_template_id")
    op.drop_column("cfg_version", "source_pipeline_id")
    op.drop_table("pipe_pipeline")
