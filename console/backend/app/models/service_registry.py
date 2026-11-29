"""服务注册与机器-模型关联（agent 自动采集，console 只存快照）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class ParamServiceRegistry(Base):
    __tablename__ = "service_registry"
    __table_args__ = (UniqueConstraint("service_id", name="uq_service_registry_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    service_id: Mapped[str] = mapped_column(String(128), nullable=False)
    machine_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="pipeline")
    engine: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    endpoint: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="registered")
    reg_info: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    model_card_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class ParamModelDeployment(Base):
    __tablename__ = "model_deployment"
    __table_args__ = (
        UniqueConstraint(
            "machine_id", "model_card_id", "service_id", name="uq_model_deployment_triple"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    machine_id: Mapped[str] = mapped_column(String(64), nullable=False)
    model_card_id: Mapped[str] = mapped_column(String(128), nullable=False)
    service_id: Mapped[str] = mapped_column(String(128), nullable=False)
    startup_params: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    agent_state: Mapped[str] = mapped_column(String(16), nullable=False, default="unregistered")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
