"""删除发布流水线台账表 cfg_release。

发布台账模块已下线（前端 VersionsView 与后端 cfg_releases 路由/服务/模型
均已移除），本迁移清理遗留表。cfg_release 只有指向 bas_cluster 的出站外键，
没有任何表引用它，drop_table 会连带删除其外键约束。

Revision ID: 0035_drop_cfg_release
Revises: 0034_deploy_agent_sync_run
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0035_drop_cfg_release"
down_revision = "0034_deploy_agent_sync_run"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_table("cfg_release")


def downgrade() -> None:
    # 按 0010 建表 + 0030 归一化后的最终形态重建（含指向 bas_cluster 的外键）。
    op.create_table(
        "cfg_release",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("version", sa.String(64), nullable=False),
        sa.Column("profile_version", sa.String(64), nullable=True),
        sa.Column("cluster_id", sa.String(64), server_default="", nullable=False),
        sa.Column("status", sa.String(16), server_default="draft", nullable=False),
        sa.Column("stage", sa.String(32), server_default="", nullable=False),
        sa.Column("rollout_pct", sa.Integer(), server_default="0", nullable=False),
        sa.Column("nodes", sa.JSON(), server_default="[]", nullable=False),
        sa.Column("changes", sa.JSON(), server_default="[]", nullable=False),
        sa.Column("created_by", sa.String(64), server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["cluster_id"],
            ["bas_cluster.name"],
            name="fk_cfg_release_cluster_id_bas_cluster",
            ondelete="RESTRICT",
        ),
    )
