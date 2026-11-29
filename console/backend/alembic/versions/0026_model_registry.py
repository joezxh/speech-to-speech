"""模型注册快照：后端参数 schema、模型卡片与机器上报。

Revision ID: 0026_model_registry
Revises: 0025_pipeline_turn_event
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0026_model_registry"
down_revision = "0025_pipeline_turn_event"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "model_backend",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("backend_name", sa.String(128), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False, server_default=""),
        sa.Column("config_prefix", sa.String(64), nullable=False, server_default=""),
        sa.Column("vram_mb", sa.Integer(), nullable=True),
        sa.Column("capabilities", sa.JSON(), nullable=False),
        sa.Column("required_extra", sa.String(64), nullable=True),
        sa.Column("param_schema", sa.JSON(), nullable=False),
        sa.Column("source", sa.String(32), nullable=False, server_default="builtin_seed"),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("backend_name", name="uq_model_backend_name"),
    )
    op.create_table(
        "model_card",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("model_id", sa.String(128), nullable=False),
        sa.Column("name", sa.String(128), nullable=False, server_default=""),
        sa.Column("kind", sa.String(16), nullable=False, server_default=""),
        sa.Column("version", sa.String(64), nullable=False, server_default=""),
        sa.Column("provider", sa.String(128), nullable=False, server_default=""),
        sa.Column("repo_id", sa.String(255), nullable=True),
        sa.Column("backend_name", sa.String(128), nullable=False, server_default=""),
        sa.Column("weight_format", sa.String(32), nullable=False, server_default=""),
        sa.Column("default_load_params", sa.JSON(), nullable=False),
        sa.Column("min_vram_gb", sa.Float(), nullable=True),
        sa.Column("license", sa.String(64), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="available"),
        sa.Column("notes", sa.String(2048), nullable=False, server_default=""),
        sa.Column("managed_status", sa.String(16), nullable=False, server_default="enabled"),
        sa.Column("managed_notes", sa.String(512), nullable=False, server_default=""),
        sa.Column("service_tags", sa.JSON(), nullable=False),
        sa.Column("source", sa.String(32), nullable=False, server_default="builtin_seed"),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("model_id", name="uq_model_card_id"),
    )
    op.create_table(
        "model_report",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("machine_id", sa.String(64), nullable=False),
        sa.Column("pipeline_version", sa.String(64), nullable=False, server_default=""),
        sa.Column("generated_at", sa.String(40), nullable=False, server_default=""),
        sa.Column("payload_digest", sa.String(64), nullable=False, server_default=""),
        sa.Column("reported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.String(16), nullable=False, server_default="ok"),
        sa.UniqueConstraint("machine_id", name="uq_model_report_machine"),
    )


def downgrade() -> None:
    op.drop_table("model_report")
    op.drop_table("model_card")
    op.drop_table("model_backend")
