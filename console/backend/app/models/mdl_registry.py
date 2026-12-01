"""模型注册快照：后端参数 schema、卡片、机器上报（pipeline 为真源）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class MdlBackend(Base):
    __tablename__ = "mdl_backend"
    __table_args__ = (UniqueConstraint("backend_name", name="uq_model_backend_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    backend_name: Mapped[str] = mapped_column(String(128), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    config_prefix: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    vram_mb: Mapped[int | None] = mapped_column(Integer, nullable=True)
    capabilities: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    required_extra: Mapped[str | None] = mapped_column(String(64), nullable=True)
    param_schema: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="builtin_seed")
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MdlCard(Base):
    __tablename__ = "mdl_card"
    __table_args__ = (UniqueConstraint("model_id", name="uq_model_card_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_id: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    kinds: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    version: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    provider: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    repo_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    backend_name: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("mdl_backend.backend_name", name="fk_mdl_card_backend_name_mdl_backend", ondelete="SET NULL"),
        nullable=False,
        default="",
    )
    weight_format: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    default_load_params: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    min_vram_gb: Mapped[float | None] = mapped_column(nullable=True)
    license: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="available")
    notes: Mapped[str] = mapped_column(String(2048), nullable=False, default="")
    model_names: Mapped[str] = mapped_column(String(2048), nullable=False, default="")
    deployment: Mapped[str] = mapped_column(String(16), nullable=False, default="local")
    managed_status: Mapped[str] = mapped_column(String(16), nullable=False, default="enabled")
    managed_notes: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    service_tags: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="builtin_seed")
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

