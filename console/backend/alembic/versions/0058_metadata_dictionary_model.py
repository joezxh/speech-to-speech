"""模型能力元数据字典按模型维度拆分。

Revision ID: 0058_metadata_dictionary_model
Revises: 0057_metadata_dictionary

字典条目新增 model_id（空串 = 通用条目，适用于所有模型），唯一键从
(category, code, locale) 扩为 (category, code, locale, model_id)，并给
model_id 建索引供「按模型查看支持情况」筛选使用。
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy import text
from alembic import op
from app.models.comments import comment_statements

revision = "0058_metadata_dictionary_model"
down_revision = "0057_metadata_dictionary"
branch_labels = None
depends_on = None

TABLE = "mdl_metadata_dictionary"
OLD_UNIQUE = "uq_mdl_metadata_dictionary_category_code_locale"
NEW_UNIQUE = "uq_mdl_metadata_dictionary_category_code_locale_model"
MODEL_INDEX = "ix_mdl_metadata_dictionary_model_id"


def _execute_comment(statement: str) -> None:
    wrapped = (
        "DO $comments$ BEGIN "
        + statement
        + "; EXCEPTION WHEN undefined_table OR undefined_column THEN NULL; END $comments$"
    )
    op.execute(text(wrapped))


def upgrade() -> None:
    op.add_column(
        TABLE,
        sa.Column("model_id", sa.String(128), nullable=False, server_default=""),
    )
    op.drop_index(OLD_UNIQUE, table_name=TABLE)
    op.create_index(
        NEW_UNIQUE,
        TABLE,
        ["category", "code", "locale", "model_id"],
        unique=True,
        postgresql_where=text("is_deleted = FALSE"),
        sqlite_where=text("is_deleted = 0"),
    )
    op.create_index(MODEL_INDEX, TABLE, ["model_id"])
    if op.get_context().dialect.name == "postgresql":
        for statement in comment_statements("postgresql"):
            if f'"{TABLE}"."model_id"' in statement:
                _execute_comment(statement)


def downgrade() -> None:
    op.drop_index(MODEL_INDEX, table_name=TABLE)
    op.drop_index(NEW_UNIQUE, table_name=TABLE)
    op.create_index(
        OLD_UNIQUE,
        TABLE,
        ["category", "code", "locale"],
        unique=True,
        postgresql_where=text("is_deleted = FALSE"),
        sqlite_where=text("is_deleted = 0"),
    )
    op.drop_column(TABLE, "model_id")
