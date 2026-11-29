"""服务注册与机器-模型部署关联。

Revision ID: 0027_service_registry
Revises: 0026_model_registry
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0027_service_registry"
down_revision = "0026_model_registry"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "service_registry",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("service_id", sa.String(128), nullable=False),
        sa.Column("machine_id", sa.String(64), nullable=False, server_default=""),
        sa.Column("kind", sa.String(32), nullable=False, server_default="pipeline"),
        sa.Column("engine", sa.String(64), nullable=False, server_default=""),
        sa.Column("port", sa.Integer(), nullable=True),
        sa.Column("endpoint", sa.String(255), nullable=False, server_default=""),
        sa.Column("state", sa.String(16), nullable=False, server_default="registered"),
        sa.Column("reg_info", sa.JSON(), nullable=False),
        sa.Column("model_card_id", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("service_id", name="uq_service_registry_id"),
    )
    op.create_table(
        "model_deployment",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("machine_id", sa.String(64), nullable=False),
        sa.Column("model_card_id", sa.String(128), nullable=False),
        sa.Column("service_id", sa.String(128), nullable=False),
        sa.Column("startup_params", sa.JSON(), nullable=False),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("agent_state", sa.String(16), nullable=False, server_default="unregistered"),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "machine_id", "model_card_id", "service_id", name="uq_model_deployment_triple"
        ),
    )


def downgrade() -> None:
    op.drop_table("model_deployment")
    op.drop_table("service_registry")
