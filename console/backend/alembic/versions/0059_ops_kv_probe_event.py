"""KV 探测观测：引擎 `KV_PROBE ` 机器行的可重建索引表。

Revision ID: 0059_ops_kv_probe_event
Revises: 0058_metadata_dictionary_model

与 `ops_turn_latency` 同一定位：这是 pipeline-stdout.log 的可重建索引，不是
台账。删表后重放日志即可完整恢复，因此只存原始字段与完整 payload，派生统计
（分位数/分组计数）在查询时计算。JSON 列使用跨 sqlite/postgresql 的 sa.JSON。
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0059_ops_kv_probe_event"
down_revision = "0058_metadata_dictionary_model"
branch_labels = None
depends_on = None

TABLE = "ops_kv_probe_event"


def upgrade() -> None:
    # BIGINT 主键在 sqlite 上退化为 INTEGER（rowid 别名，自增可靠），
    # 在 postgresql 上保持 BIGINT IDENTITY/SERIAL 语义。
    op.create_table(
        TABLE,
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("session_id", sa.String(length=128), nullable=False),
        sa.Column("turn_id", sa.String(length=128), nullable=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False, server_default="engine"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("lcp_version", sa.Integer(), nullable=True),
        sa.Column("lcp_kept", sa.Integer(), nullable=True),
        sa.Column("lcp_tail", sa.Integer(), nullable=True),
        sa.Column("n_reused", sa.Integer(), nullable=True),
        sa.Column("n_decoded", sa.Integer(), nullable=True),
        sa.Column("probe_ms", sa.Float(), nullable=True),
        sa.Column("decision", sa.String(length=32), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=f"pk_{TABLE}"),
    )
    op.create_index("ix_ops_kv_probe_event_ts", TABLE, ["ts"])
    op.create_index("ix_ops_kv_probe_event_session_id", TABLE, ["session_id"])
    op.create_index("ix_ops_kv_probe_event_event_type", TABLE, ["event_type"])
    op.create_index("ix_ops_kv_probe_event_session_ts", TABLE, ["session_id", "ts"])


def downgrade() -> None:
    op.drop_index("ix_ops_kv_probe_event_session_ts", table_name=TABLE)
    op.drop_index("ix_ops_kv_probe_event_event_type", table_name=TABLE)
    op.drop_index("ix_ops_kv_probe_event_session_id", table_name=TABLE)
    op.drop_index("ix_ops_kv_probe_event_ts", table_name=TABLE)
    op.drop_table(TABLE)
