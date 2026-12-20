"""模型能力元数据字典表（语言/情感/方言/语速/音色）。

一张表按 category 区分五类元数据，一行一个 locale（中英文各一行），
再按 model_id 区分模型；空串表示通用条目（适用于所有模型）。
(cat, code, locale, model_id) 唯一（排除软删）。数据由迁移 seed 预置，管理端可 CRUD。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text, true, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow

CATEGORY_LANGUAGE = "language"
CATEGORY_EMOTION = "emotion"
CATEGORY_DIALECT = "dialect"
CATEGORY_SPEED = "speed"
CATEGORY_VOICE = "voice"
CATEGORIES = (CATEGORY_LANGUAGE, CATEGORY_EMOTION, CATEGORY_DIALECT, CATEGORY_SPEED, CATEGORY_VOICE)

DEFAULT_LOCALE = "zh-CN"
LOCALES = ("zh-CN", "en-US")


class MetadataDictionary(Base):
    """ASR/TTS 模型支持的语言、情感、方言、语速、音色元数据（双语字典）。"""

    __tablename__ = "mdl_metadata_dictionary"
    __table_args__ = (
        Index(
            "uq_mdl_metadata_dictionary_category_code_locale_model",
            "category",
            "code",
            "locale",
            "model_id",
            unique=True,
            postgresql_where=text("is_deleted = FALSE"),
            sqlite_where=text("is_deleted = 0"),
        ),
        Index("ix_mdl_metadata_dictionary_category_locale", "category", "locale"),
        Index("ix_mdl_metadata_dictionary_model_id", "model_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    code: Mapped[str] = mapped_column(String(128), nullable=False)
    locale: Mapped[str] = mapped_column(String(16), nullable=False)
    model_id: Mapped[str] = mapped_column(
        String(128), nullable=False, default="", server_default=""
    )
    label: Mapped[str] = mapped_column(String(128), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
