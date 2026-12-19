"""model provider（供应商配置）：独立表 + mdl_card.provider FK。

Revision ID: 0042_mdl_provider
Revises: 0041_drop_unused_config_columns
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import context, op

revision = "0042_mdl_provider"
down_revision = "0041_drop_unused_config_columns"
branch_labels = None
depends_on = None

_SELF_PROVIDER_ID = "self"


def upgrade() -> None:
    op.create_table(
        "mdl_provider",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("provider_id", sa.String(64), nullable=False),
        sa.Column("name", sa.String(128), nullable=False, server_default=""),
        sa.Column("type", sa.String(32), nullable=False, server_default="self"),
        sa.Column("apikey", sa.String(512), nullable=True),
        sa.Column("baseurl", sa.String(512), nullable=True),
        sa.Column("timeout_sec", sa.Float(), nullable=True),
        sa.Column("retry_policy", sa.JSON(), nullable=False),
        sa.Column("extra_config", sa.JSON(), nullable=False),
        sa.Column("notes", sa.String(1024), nullable=False, server_default=""),
        sa.Column("source", sa.String(32), nullable=False, server_default="builtin_seed"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("provider_id", name="uq_mdl_provider_id"),
    )

    # SQLite 无 now() 函数（同 0006 的处理）：datetime('now') 与 PG 语义对齐。
    now_expr = "now()" if op.get_bind().dialect.name == "postgresql" else "datetime('now')"
    op.execute(
        sa.text(
            f"""
            INSERT INTO mdl_provider
            (provider_id, name, type, apikey, baseurl, timeout_sec, retry_policy,
             extra_config, notes, source, created_at, updated_at)
            VALUES
            ('self', 'Local Self-Hosted', 'self', NULL, NULL, NULL,
             '{{}}', '{{}}', '本地部署模型，无需第三方凭证', 'builtin_seed',
             {now_expr}, {now_expr})
            """
        )
    )

    provider_column = sa.Column(
        "provider_id",
        sa.String(64),
        sa.ForeignKey("mdl_provider.provider_id", name="fk_mdl_card_provider_id_mdl_provider", ondelete="SET NULL"),
        nullable=True,
    )
    if op.get_bind().dialect.name == "sqlite":
        if context.is_offline_mode():
            # 离线 --sql 渲染：batch 重建需反射真实库，不可用（同 0041 的说明）；
            # ALTER TABLE ADD COLUMN 本身支持内联 REFERENCES 子句，直接出语句。
            op.execute(
                sa.text(
                    "ALTER TABLE mdl_card ADD COLUMN provider_id VARCHAR(64) "
                    "REFERENCES mdl_provider (provider_id) ON DELETE SET NULL"
                )
            )
        else:
            # SQLite 不支持 ALTER ADD CONSTRAINT，FK 只能走 batch 重建表。
            with op.batch_alter_table("mdl_card") as batch_op:
                batch_op.add_column(provider_column)
    else:
        op.add_column("mdl_card", provider_column)

    op.execute(
        sa.text(
            """
            UPDATE mdl_card
            SET provider_id = 'self'
            WHERE provider_id IS NULL
            """
        )
    )

    op.drop_column("mdl_card", "provider")


def downgrade() -> None:
    op.add_column(
        "mdl_card",
        sa.Column("provider", sa.String(128), nullable=False, server_default=""),
    )
    op.execute(
        sa.text(
            """
            UPDATE mdl_card
            SET provider = COALESCE(provider_id, '')
            """
        )
    )
    if op.get_bind().dialect.name == "sqlite":
        # SQLite 无 DROP CONSTRAINT 语法，删 FK 走 batch 重建（同 upgrade 的说明）。
        with op.batch_alter_table("mdl_card") as batch_op:
            batch_op.drop_constraint("fk_mdl_card_provider_id_mdl_provider", type_="foreignkey")
    else:
        op.drop_constraint("fk_mdl_card_provider_id_mdl_provider", "mdl_card", type_="foreignkey")
    op.drop_column("mdl_card", "provider_id")
    op.drop_table("mdl_provider")