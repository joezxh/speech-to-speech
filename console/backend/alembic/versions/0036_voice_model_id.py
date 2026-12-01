"""音色表关联模型注册表：记录音色所属的语音模型与默认音色来源。

Revision ID: 0036_voice_model_id
Revises: 0035_drop_cfg_release
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0036_voice_model_id"
down_revision = "0035_drop_cfg_release"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("bas_voice", sa.Column("model_id", sa.String(128), nullable=True))
    op.create_index("ix_bas_voice_model_id", "bas_voice", ["model_id"])


def downgrade() -> None:
    op.drop_index("ix_bas_voice_model_id", table_name="bas_voice")
    op.drop_column("bas_voice", "model_id")
