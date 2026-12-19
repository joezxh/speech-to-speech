"""参数目录元数据表（设计 2026-12-07 §3.1）。

两张表对应 `parameter-catalog.yaml` 的两个段：

- `MetaCatalogEntry` ← `parameters` 段（pipeline 引擎参数，228 条），按
  (stage, backend, name) 唯一，backend 可空表示通用。
- `MetaCatalogConsoleEntry` ← `console_parameters` 段（控制台配置项，58 条），
  按 (stage, name) 唯一，必填 env_name。

0044 建表时是 immutable 元数据；0046 加了软删与更新时间后变成可维护资源——
前端 CRUD 只写库，YAML 降为初始种子。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class MetaCatalogEntry(Base):
    """pipeline 引擎参数目录条目。"""

    __tablename__ = "meta_catalog_entry"
    __table_args__ = (
        Index(
            "uq_meta_catalog_entry_stage_backend_name",
            "stage",
            "backend",
            "name",
            unique=True,
            postgresql_where=text("is_deleted = FALSE"),
            sqlite_where=text("is_deleted = 0"),
        ),
        Index("ix_meta_catalog_entry_stage", "stage"),
        Index("ix_meta_catalog_entry_exposure", "exposure"),
        Index("ix_meta_catalog_entry_backend", "backend"),
        Index("ix_meta_catalog_capability", "capability_key", "stage", "backend"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    catalog_version: Mapped[str] = mapped_column(
        String(32), nullable=False, default="s2s-parameter-catalog-v1"
    )
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    backend: Mapped[str | None] = mapped_column(String(64), nullable=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    param_type: Mapped[str] = mapped_column(String(16), nullable=False)
    default_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    choices_json: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    is_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_priority: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    effect: Mapped[str] = mapped_column(String(16), nullable=False)
    exposure: Mapped[str] = mapped_column(String(16), nullable=False)
    impact: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    change_cost: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    risk: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_ref: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    what: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    scope: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    product_baseline: Mapped[Any | None] = mapped_column(JSON, nullable=True)
    anchor: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    backend_key: Mapped[str] = mapped_column(String(128), nullable=False, default="", server_default="")
    capability_key: Mapped[str | None] = mapped_column(String(32), nullable=True)
    value_source: Mapped[str] = mapped_column(String(32), nullable=False, default="static", server_default="static")
    depends_on: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list, server_default="[]")
    mutex_group: Mapped[str | None] = mapped_column(String(64), nullable=True)
    default_policy: Mapped[str] = mapped_column(String(32), nullable=False, default="model_then_catalog", server_default="model_then_catalog")
    unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    step: Mapped[float | None] = mapped_column(Float, nullable=True)
    ui_group: Mapped[str | None] = mapped_column(String(32), nullable=True)
    capability_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    generated_from: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    generated_at: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    @property
    def key(self) -> str:
        return f"{self.stage}.{self.name}"


class MetaCatalogConsoleEntry(Base):
    """控制台配置项元数据条目。"""

    __tablename__ = "meta_catalog_console_entry"
    __table_args__ = (
        Index(
            "uq_meta_catalog_console_entry_stage_name",
            "stage",
            "name",
            unique=True,
            postgresql_where=text("is_deleted = FALSE"),
            sqlite_where=text("is_deleted = 0"),
        ),
        Index("ix_meta_catalog_console_entry_stage", "stage"),
        Index("ix_meta_catalog_console_entry_env", "env_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    catalog_version: Mapped[str] = mapped_column(
        String(32), nullable=False, default="s2s-parameter-catalog-v1"
    )
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    env_name: Mapped[str] = mapped_column(String(64), nullable=False)
    param_type: Mapped[str] = mapped_column(String(16), nullable=False)
    choices_json: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    minimum: Mapped[float | None] = mapped_column(Float, nullable=True)
    maximum: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_priority: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    effect: Mapped[str] = mapped_column(String(16), nullable=False)
    exposure: Mapped[str] = mapped_column(String(16), nullable=False)
    impact: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    change_cost: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    risk: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_ref: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    what: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    @property
    def key(self) -> str:
        return f"{self.stage}.{self.name}"
