"""Agent 同步关联映射快照表。

Revision ID: 0034_deploy_agent_sync_run
Revises: 0033_model_card_kinds
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0034_deploy_agent_sync_run"
down_revision = "0033_model_card_kinds"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "deploy_agent_sync_run",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("machine_id", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="ok"),
        sa.Column("actor", sa.String(64), nullable=False, server_default=""),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("associations", sa.JSON(), nullable=False),
        sa.Column("missing", sa.JSON(), nullable=False),
        sa.Column("degraded", sa.JSON(), nullable=False),
        sa.Column("errors", sa.JSON(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["machine_id"],
            ["bas_machine.machine_id"],
            name="fk_deploy_agent_sync_run_machine_id_bas_machine",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_deploy_agent_sync_run_machine_id",
        "deploy_agent_sync_run",
        ["machine_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_deploy_agent_sync_run_machine_id", table_name="deploy_agent_sync_run")
    op.drop_table("deploy_agent_sync_run")
