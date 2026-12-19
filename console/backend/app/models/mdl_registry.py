"""模型注册快照：后端参数 schema、供应商配置、卡片、机器上报（pipeline 为真源）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.secrets import EncryptedString
from app.db.base import Base, utcnow


class MdlProvider(Base):
    __tablename__ = "mdl_provider"
    __table_args__ = (UniqueConstraint("provider_id", name="uq_mdl_provider_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    type: Mapped[str] = mapped_column(String(32), nullable=False, default="self")
    apikey: Mapped[str | None] = mapped_column(EncryptedString(2048), nullable=True)
    baseurl: Mapped[str | None] = mapped_column(String(512), nullable=True)
    timeout_sec: Mapped[float | None] = mapped_column(nullable=True)
    retry_policy: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    extra_config: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    notes: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="builtin_seed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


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
    display_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    description: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    notes: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="implemented")
    doc_url: Mapped[str | None] = mapped_column(String(512), nullable=True)


class MdlCard(Base):
    __tablename__ = "mdl_card"
    __table_args__ = (UniqueConstraint("model_id", name="uq_model_card_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_id: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    kinds: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    version: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    provider_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("mdl_provider.provider_id", name="fk_mdl_card_provider_id_mdl_provider", ondelete="SET NULL"),
        nullable=True,
    )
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
    model_file_names: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    deployment: Mapped[str] = mapped_column(String(16), nullable=False, default="local")
    managed_status: Mapped[str] = mapped_column(String(16), nullable=False, default="enabled")
    managed_notes: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    service_tags: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    metadata_schema_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    voice_capabilities: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict, server_default="{}")
    emotion_capabilities: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict, server_default="{}")
    language_capabilities: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict, server_default="{}")
    dialect_capabilities: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict, server_default="{}")
    speed_capabilities: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict, server_default="{}")
    capability_source: Mapped[str] = mapped_column(String(32), nullable=False, default="derived", server_default="derived")
    capability_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="builtin_seed")
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class MdlCardVoice(Base):
    __tablename__ = "mdl_card_voice"
    __table_args__ = (UniqueConstraint("model_id", "voice_id", name="uq_mdl_card_voice"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("mdl_card.model_id", name="fk_mdl_card_voice_model_id_mdl_card", ondelete="CASCADE"),
        nullable=False,
    )
    voice_id: Mapped[str] = mapped_column(String(128), nullable=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False, default="builtin")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    languages: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    dialects: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    emotion_modes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="manual")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )