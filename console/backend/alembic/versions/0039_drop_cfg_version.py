"""移除发布/版本台账 cfg_version 及审计表对它的引用。

Revision ID: 0039_drop_cfg_version
Revises: 0038_model_card_file_names

发布功能整体下线：删除 cfg_version 表（含 source_pipeline_id /
source_template_id / spec_hash 溯源列），并删除 ops_audit 的版本列及其外键。
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import context, op

revision = "0039_drop_cfg_version"
down_revision = "0038_model_card_file_names"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if context.is_offline_mode():
        # 离线（--sql）无法 inspect：按完整迁移链的已知状态输出，
        # 与 scripts/dump_schema_sql.py 生成的 init SQL 保持一致。
        if bind.dialect.name == "sqlite":
            op.drop_column("ops_audit", "version")
        else:
            op.execute(
                sa.text(
                    'ALTER TABLE "ops_audit" DROP CONSTRAINT IF EXISTS'
                    ' "fk_ops_audit_profile_version_cfg_version"'
                )
            )
            op.execute(sa.text('ALTER TABLE "ops_audit" DROP COLUMN IF EXISTS "version"'))
        op.execute(sa.text('DROP TABLE IF EXISTS "cfg_version"'))
        return
    inspector = sa.inspect(bind)
    fks = [
        fk.get("name")
        for fk in inspector.get_foreign_keys("ops_audit")
        if fk.get("referred_table") == "cfg_version" and fk.get("name")
    ]
    audit_cols = {c["name"] for c in inspector.get_columns("ops_audit")}
    drop_version = "version" in audit_cols

    if bind.dialect.name == "sqlite":
        # SQLite 不支持 ALTER TABLE DROP CONSTRAINT / DROP COLUMN（旧版）：
        # batch 模式通过 copy-and-move 重建表。
        if fks or drop_version:
            with op.batch_alter_table("ops_audit") as batch_op:
                for name in fks:
                    batch_op.drop_constraint(name, type_="foreignkey")
                if drop_version:
                    batch_op.drop_column("version")
    else:
        for name in fks:
            op.execute(sa.text(f'ALTER TABLE "ops_audit" DROP CONSTRAINT "{name}"'))
        if drop_version:
            op.drop_column("ops_audit", "version")

    if "cfg_version" in inspector.get_table_names():
        op.drop_table("cfg_version")


def _recreate_cfg_version() -> None:
    op.create_table(
        "cfg_version",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("profile", sa.String(length=64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="publishing"),
        sa.Column("note", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("author", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("yaml_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("yaml_sha256", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("env_sha256", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("source_pipeline_id", sa.Integer(), nullable=True),
        sa.Column("source_template_id", sa.Integer(), nullable=True),
        sa.Column("spec_hash", sa.String(length=64), nullable=True),
        sa.Column("duration_s", sa.Float(), nullable=True),
        sa.Column("rolled_back_to", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(length=48), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("profile", "version", name="uq_param_version_profile_version"),
    )


def downgrade() -> None:
    _recreate_cfg_version()
    op.add_column("ops_audit", sa.Column("version", sa.Integer(), nullable=True))
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("ops_audit") as batch_op:
            batch_op.create_foreign_key(
                "fk_ops_audit_profile_version_cfg_version",
                "cfg_version",
                ["profile", "version"],
                ["profile", "version"],
                ondelete="SET NULL",
            )
    else:
        op.create_foreign_key(
            "fk_ops_audit_profile_version_cfg_version",
            "ops_audit",
            "cfg_version",
            ["profile", "version"],
            ["profile", "version"],
            ondelete="SET NULL",
        )
