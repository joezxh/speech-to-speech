"""模型能力元数据字典表（语言/情感/方言/语速，中英双语）。

Revision ID: 0057_metadata_dictionary
Revises: 0056_schema_module_refactor

一张表按 category 区分四类元数据，一行一个 locale，(category, code, locale)
唯一（排除软删）。初始数据由 app/seed_data/metadata_dictionary.json 在线 seed，
离线 SQL 不渲染 seed（与 0053 同范式）；手工导入用
alembic/sql/seed-metadata-dictionary-{dialect}.sql。
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy import text
from alembic import context, op
from app.models.comments import comment_statements

revision = "0057_metadata_dictionary"
down_revision = "0056_schema_module_refactor"
branch_labels = None
depends_on = None

SEED = Path(__file__).resolve().parents[2] / "app" / "seed_data" / "metadata_dictionary.json"

TABLE = sa.table(
    "mdl_metadata_dictionary",
    sa.column("category", sa.String),
    sa.column("code", sa.String),
    sa.column("locale", sa.String),
    sa.column("label", sa.String),
    sa.column("sort_order", sa.Integer),
    sa.column("enabled", sa.Boolean),
    sa.column("description", sa.Text),
    sa.column("created_at", sa.DateTime(timezone=True)),
    sa.column("updated_at", sa.DateTime(timezone=True)),
    sa.column("is_deleted", sa.Boolean),
    sa.column("deleted_at", sa.DateTime(timezone=True)),
)


def _create() -> None:
    op.create_table(
        "mdl_metadata_dictionary",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("code", sa.String(128), nullable=False),
        sa.Column("locale", sa.String(16), nullable=False),
        sa.Column("label", sa.String(128), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "uq_mdl_metadata_dictionary_category_code_locale",
        "mdl_metadata_dictionary",
        ["category", "code", "locale"],
        unique=True,
        postgresql_where=text("is_deleted = FALSE"),
        sqlite_where=text("is_deleted = 0"),
    )
    op.create_index(
        "ix_mdl_metadata_dictionary_category_locale",
        "mdl_metadata_dictionary",
        ["category", "locale"],
    )


def _seed() -> None:
    if context.is_offline_mode() or not SEED.is_file():
        return
    payload = json.loads(SEED.read_text(encoding="utf-8"))
    bind = op.get_bind()
    existing = {
        tuple(row)
        for row in bind.execute(
            sa.select(TABLE.c.category, TABLE.c.code, TABLE.c.locale)
        )
    }
    now = datetime.now(UTC)
    rows: list[dict] = []
    for item in payload.get("items") or []:
        category = str(item["category"])
        code = str(item["code"])
        sort_order = int(item.get("sortOrder", 0))
        enabled = bool(item.get("enabled", True))
        for locale, label in (item.get("labels") or {}).items():
            if (category, code, locale) in existing:
                continue
            rows.append(
                {
                    "category": category,
                    "code": code,
                    "locale": locale,
                    "label": str(label),
                    "sort_order": sort_order,
                    "enabled": enabled,
                    "description": None,
                    "created_at": now,
                    "updated_at": now,
                    "is_deleted": False,
                    "deleted_at": None,
                }
            )
    if rows:
        op.bulk_insert(TABLE, rows)


def _execute_comment(statement: str) -> None:
    wrapped = (
        "DO $comments$ BEGIN "
        + statement
        + "; EXCEPTION WHEN undefined_table OR undefined_column THEN NULL; END $comments$"
    )
    op.execute(sa.text(wrapped))


def upgrade() -> None:
    _create()
    _seed()
    if op.get_context().dialect.name == "postgresql":
        for statement in comment_statements("postgresql"):
            if '"mdl_metadata_dictionary"' in statement:
                _execute_comment(statement)


def downgrade() -> None:
    op.drop_index("ix_mdl_metadata_dictionary_category_locale", table_name="mdl_metadata_dictionary")
    op.drop_index(
        "uq_mdl_metadata_dictionary_category_code_locale", table_name="mdl_metadata_dictionary"
    )
    op.drop_table("mdl_metadata_dictionary")
