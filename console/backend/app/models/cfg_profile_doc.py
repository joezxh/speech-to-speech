"""配置档基底文档表（2026-12-17，参数唯一来源 DB 化）。

运行时渲染基底**只从这里读**；盘上的 `config/<profile>.yaml` 与 `<profile>.env`
降级为首次导入种子（`scripts/import_profile_docs.py`）。

整文档 JSON 存取而非逐参数行：基底含目录未覆盖的结构字段（blocks/pipelines
骨架、端口、schema_version……），`layout.locate` / `renderer.render_yaml` 的
「基底 + patch 覆盖」模型直接吃这份文档，逐参数行会丢掉目录之外的骨架。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class CfgProfileBaseline(Base):
    """一个配置档的基底文档：完整 YAML 文档 + 基底 `.env` 键值。"""

    __tablename__ = "cfg_profile_baseline"

    # 配置档名（= 原 `config/<profile>.yaml` 的文件名主干，如 prod / prod.local）。
    profile: Mapped[str] = mapped_column(String(64), primary_key=True)
    # 基底 YAML 文档全文（已解析的映射）。渲染时按 layout 定位逐键覆盖。
    document: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    # 基底 `.env` 键值（解析后的 {NAME: value}）；与 document 同批次导入。
    env: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    # 导入来源（相对仓库根的路径），只作审计与排障线索。
    source: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
