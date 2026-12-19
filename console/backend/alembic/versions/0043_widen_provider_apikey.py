"""mdl_provider.apikey 列宽放大，以容纳 Fernet 加密后的密文。

Revision ID: 0043_widen_provider_apikey
Revises: 0042_mdl_provider
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0043_widen_provider_apikey"
down_revision = "0042_mdl_provider"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        # SQLite 不强制 VARCHAR 长度（512 与 2048 同为 TEXT 亲和），加宽无意义；
        # 且 SQLite 无 ALTER COLUMN TYPE，batch 重建在离线渲染时不可行。跳过。
        return
    op.alter_column(
        "mdl_provider",
        "apikey",
        existing_type=sa.String(512),
        type_=sa.String(2048),
        existing_nullable=True,
    )


def downgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        # 同 upgrade：SQLite 无需收窄。
        return
    op.alter_column(
        "mdl_provider",
        "apikey",
        existing_type=sa.String(2048),
        type_=sa.String(512),
        existing_nullable=True,
    )