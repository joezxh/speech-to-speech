"""meta_catalog 两表加软删列与更新时间（设计 2026-12-07 §3.1）。

前端元数据 CRUD 打破了 0044 的 immutable 假设：需要 is_deleted / deleted_at
做软删（pipe_pipeline.document 等 JSON 列里存着 catalog key，硬删会让引用悬空），
需要 updated_at 记录变更时刻。

唯一约束改为部分唯一索引（WHERE is_deleted = FALSE）：否则软删一行后
同名键建不回来。

Revision ID: 0046_meta_catalog_crud
Revises: 0045_refresh_comments_0044
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import context, op

revision = "0046_meta_catalog_crud"
down_revision = "0045_refresh_comments_0044"
branch_labels = None
depends_on = None

_TABLES = ("meta_catalog_entry", "meta_catalog_console_entry")


def upgrade() -> None:
    for table in _TABLES:
        op.add_column(
            table,
            sa.Column("is_deleted", sa.Boolean(), server_default=sa.false(), nullable=False),
        )
        op.add_column(
            table,
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.add_column(
            table,
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
        )

    # 离线 --sql 渲染时 SQLite 的 batch 需反射真实库，不可用（同 0041 的说明）；
    # 跳过旧全量唯一约束的删除，部分唯一索引仍照常创建。语义差异仅限手工
    # 初始化的 SQLite 库；在线迁移（含 SQLite）与 PG 不受影响。
    skip_drop = op.get_bind().dialect.name == "sqlite" and context.is_offline_mode()

    # 部分唯一索引：软删行不占唯一位，同名键可重建。
    if not skip_drop:
        with op.batch_alter_table("meta_catalog_entry") as batch:
            batch.drop_constraint("uq_meta_catalog_entry_stage_backend_name", type_="unique")
    op.create_index(
        "uq_meta_catalog_entry_stage_backend_name",
        "meta_catalog_entry",
        ["stage", "backend", "name"],
        unique=True,
        postgresql_where=sa.text("is_deleted = FALSE"),
        sqlite_where=sa.text("is_deleted = 0"),
    )
    if not skip_drop:
        with op.batch_alter_table("meta_catalog_console_entry") as batch:
            batch.drop_constraint("uq_meta_catalog_console_entry_stage_name", type_="unique")
    op.create_index(
        "uq_meta_catalog_console_entry_stage_name",
        "meta_catalog_console_entry",
        ["stage", "name"],
        unique=True,
        postgresql_where=sa.text("is_deleted = FALSE"),
        sqlite_where=sa.text("is_deleted = 0"),
    )


def downgrade() -> None:
    op.drop_index("uq_meta_catalog_console_entry_stage_name", table_name="meta_catalog_console_entry")
    with op.batch_alter_table("meta_catalog_console_entry") as batch:
        batch.create_unique_constraint("uq_meta_catalog_console_entry_stage_name", ["stage", "name"])
    op.drop_index("uq_meta_catalog_entry_stage_backend_name", table_name="meta_catalog_entry")
    with op.batch_alter_table("meta_catalog_entry") as batch:
        batch.create_unique_constraint(
            "uq_meta_catalog_entry_stage_backend_name",
            ["stage", "backend", "name"],
        )
    for table in _TABLES:
        op.drop_column(table, "updated_at")
        op.drop_column(table, "deleted_at")
        op.drop_column(table, "is_deleted")
