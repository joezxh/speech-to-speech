"""删除只写不读的配置元信息列（2026-12-03 参数清理）。

清理判据：列只在 repository 写入、没有任何业务读取者；类型、分组与版本
语义分别由参数目录和审计表承担，库里留副本既无消费者又会误导阅读。

- cfg_config: value_type / section / version
- cfg_front_setting: value_type
- cfg_machine_value: config_version / reported_by

MdlBackend 的 capabilities / config_prefix / required_extra / synced_at
由 backend_json() 与模型页真实读取，本次保留。

Revision ID: 0041_drop_unused_config_columns
Revises: 0040_pipe_bindings
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import context, op

revision = "0041_drop_unused_config_columns"
down_revision = "0040_pipe_bindings"
branch_labels = None
depends_on = None

DROPS: dict[str, tuple[str, ...]] = {
    "cfg_config": ("value_type", "section", "version"),
    "cfg_front_setting": ("value_type",),
    "cfg_machine_value": ("config_version", "reported_by"),
}

ADD_BACK: dict[str, tuple[tuple[str, sa.types.TypeEngine, object], ...]] = {
    "cfg_config": (
        ("value_type", sa.String(16), "str"),
        ("section", sa.String(32), "console"),
        ("version", sa.Integer(), 1),
    ),
    "cfg_front_setting": (("value_type", sa.String(16), "str"),),
    "cfg_machine_value": (
        ("config_version", sa.Integer(), 0),
        ("reported_by", sa.String(64), "agent"),
    ),
}


def _server_default(value: object):
    if isinstance(value, int):
        return sa.text(str(value))
    return sa.text("'" + str(value) + "'")


def upgrade() -> None:
    bind = op.get_bind()
    sqlite = bind.dialect.name == "sqlite"
    if sqlite and context.is_offline_mode():
        # 离线 --sql 无连接可反射，batch 重建必报错（同 0029 的说明）；
        # SQLite 3.35+ 原生支持 DROP COLUMN，直接出 ALTER，与在线重建结果一致。
        for table, columns in DROPS.items():
            for name in columns:
                op.execute(sa.text(f'ALTER TABLE "{table}" DROP COLUMN "{name}"'))
        return
    if sqlite:
        for table, columns in DROPS.items():
            with op.batch_alter_table(table) as batch_op:
                for name in columns:
                    batch_op.drop_column(name)
        return
    if context.is_offline_mode():
        for table, columns in DROPS.items():
            for name in columns:
                op.execute(sa.text(f'ALTER TABLE "{table}" DROP COLUMN IF EXISTS "{name}"'))
        return
    inspector = sa.inspect(bind)
    for table, columns in DROPS.items():
        existing = {row["name"] for row in inspector.get_columns(table)}
        for name in columns:
            if name in existing:
                op.drop_column(table, name)


def downgrade() -> None:
    bind = op.get_bind()
    sqlite = bind.dialect.name == "sqlite"
    if sqlite:
        for table, columns in ADD_BACK.items():
            with op.batch_alter_table(table) as batch_op:
                for name, type_, default in columns:
                    batch_op.add_column(
                        sa.Column(
                            name, type_, nullable=False, server_default=_server_default(default)
                        )
                    )
        return
    inspector = sa.inspect(bind)
    for table, columns in ADD_BACK.items():
        existing = {row["name"] for row in inspector.get_columns(table)}
        for name, type_, default in columns:
            if name not in existing:
                op.add_column(
                    table,
                    sa.Column(
                        name, type_, nullable=False, server_default=_server_default(default)
                    ),
                )
