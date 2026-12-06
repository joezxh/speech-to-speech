"""model provider（供应商配置）：独立表 + mdl_card.provider FK。

Revision ID: 0042_mdl_provider
Revises: 0041_drop_unused_config_columns
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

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

    op.execute(
        sa.text(
            """
            INSERT INTO mdl_provider
            (provider_id, name, type, apikey, baseurl, timeout_sec, retry_policy,
             extra_config, notes, source, created_at, updated_at)
            VALUES
            ('self', 'Local Self-Hosted', 'self', NULL, NULL, NULL,
             '{}', '{}', '本地部署模型，无需第三方凭证', 'builtin_seed',
             now(), now())
            """
        )
    )

    op.add_column(
        "mdl_card",
        sa.Column(
            "provider_id",
            sa.String(64),
            sa.ForeignKey("mdl_provider.provider_id", name="fk_mdl_card_provider_id_mdl_provider", ondelete="SET NULL"),
            nullable=True,
        ),
    )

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
    op.drop_constraint("fk_mdl_card_provider_id_mdl_provider", "mdl_card", type_="foreignkey")
    op.drop_column("mdl_card", "provider_id")
    op.drop_table("mdl_provider")