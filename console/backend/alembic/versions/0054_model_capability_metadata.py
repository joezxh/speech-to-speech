"""模型能力元数据（音色/情感/语言/方言/语速）与绑定能力快照。

Revision ID: 0054_model_capability_metadata
Revises: 0053_sync_parameter_catalog
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0054_model_capability_metadata"
down_revision = "0053_sync_parameter_catalog"
branch_labels = None
depends_on = None


def _add_column(table: str, column: sa.Column) -> None:
    op.add_column(table, column)


def upgrade() -> None:
    _add_column("mdl_card", sa.Column("metadata_schema_version", sa.Integer(), nullable=False, server_default="1"))
    for name in (
        "voice_capabilities",
        "emotion_capabilities",
        "language_capabilities",
        "dialect_capabilities",
        "speed_capabilities",
    ):
        _add_column("mdl_card", sa.Column(name, sa.JSON(), nullable=False, server_default="{}"))
    _add_column("mdl_card", sa.Column("capability_source", sa.String(length=32), nullable=False, server_default="derived"))
    _add_column("mdl_card", sa.Column("capability_updated_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "mdl_card_voice",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("model_id", sa.String(length=128), nullable=False),
        sa.Column("voice_id", sa.String(length=128), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False, server_default="builtin"),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("languages", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("dialects", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("emotion_modes", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("source", sa.String(length=32), nullable=False, server_default="manual"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["model_id"], ["mdl_card.model_id"], name="fk_mdl_card_voice_model_id_mdl_card", ondelete="CASCADE"),
        sa.UniqueConstraint("model_id", "voice_id", name="uq_mdl_card_voice"),
    )
    op.create_index("ix_mdl_card_voice_voice_id", "mdl_card_voice", ["voice_id"])

    _add_column("meta_catalog_entry", sa.Column("backend_key", sa.String(length=128), nullable=False, server_default=""))
    _add_column("meta_catalog_entry", sa.Column("capability_key", sa.String(length=32), nullable=True))
    _add_column("meta_catalog_entry", sa.Column("value_source", sa.String(length=32), nullable=False, server_default="static"))
    _add_column("meta_catalog_entry", sa.Column("depends_on", sa.JSON(), nullable=False, server_default="[]"))
    _add_column("meta_catalog_entry", sa.Column("mutex_group", sa.String(length=64), nullable=True))
    _add_column("meta_catalog_entry", sa.Column("default_policy", sa.String(length=32), nullable=False, server_default="model_then_catalog"))
    _add_column("meta_catalog_entry", sa.Column("unit", sa.String(length=16), nullable=True))
    _add_column("meta_catalog_entry", sa.Column("step", sa.Float(), nullable=True))
    _add_column("meta_catalog_entry", sa.Column("ui_group", sa.String(length=32), nullable=True))
    _add_column("meta_catalog_entry", sa.Column("capability_order", sa.Integer(), nullable=False, server_default="0"))
    op.create_index("ix_meta_catalog_capability", "meta_catalog_entry", ["capability_key", "stage", "backend"])
    op.execute("UPDATE meta_catalog_entry SET backend_key = COALESCE(backend, '')")
    op.create_index(
        "ix_meta_catalog_stage_backend_key_name",
        "meta_catalog_entry",
        ["stage", "backend_key", "name"],
    )

    _add_column("pipe_pipeline_model", sa.Column("capability_snapshot", sa.JSON(), nullable=False, server_default="{}"))
    _add_column("pipe_pipeline_model", sa.Column("model_metadata_version", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    with op.batch_alter_table("pipe_pipeline_model") as batch:
        batch.drop_column("model_metadata_version")
        batch.drop_column("capability_snapshot")

    op.drop_index("ix_meta_catalog_stage_backend_key_name", table_name="meta_catalog_entry")
    op.drop_index("ix_meta_catalog_capability", table_name="meta_catalog_entry")
    with op.batch_alter_table("meta_catalog_entry") as batch:
        for name in (
            "capability_order",
            "ui_group",
            "step",
            "unit",
            "default_policy",
            "mutex_group",
            "depends_on",
            "value_source",
            "capability_key",
            "backend_key",
        ):
            batch.drop_column(name)

    op.drop_index("ix_mdl_card_voice_voice_id", table_name="mdl_card_voice")
    op.drop_table("mdl_card_voice")
    with op.batch_alter_table("mdl_card") as batch:
        for name in (
            "capability_updated_at",
            "capability_source",
            "speed_capabilities",
            "dialect_capabilities",
            "language_capabilities",
            "emotion_capabilities",
            "voice_capabilities",
            "metadata_schema_version",
        ):
            batch.drop_column(name)
