"""服务注册与机器-模型关联（agent 自动采集，console 只存快照）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class MdlService(Base):
    __tablename__ = "mdl_service"
    __table_args__ = (UniqueConstraint("service_id", name="uq_service_registry_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    service_id: Mapped[str] = mapped_column(String(128), nullable=False)
    machine_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("bas_machine.machine_id", name="fk_mdl_service_machine_id_bas_machine", ondelete="SET NULL"),
        nullable=False,
        default="",
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="pipeline")
    engine: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    endpoint: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="registered")
    reg_info: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    model_card_id: Mapped[str | None] = mapped_column(
        String(128),
        ForeignKey("mdl_card.model_id", name="fk_mdl_service_model_card_id_mdl_card", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class MdlDeployment(Base):
    __tablename__ = "mdl_deployment"
    __table_args__ = (
        UniqueConstraint(
            "machine_id", "model_card_id", "service_id", name="uq_model_deployment_triple"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    machine_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("bas_machine.machine_id", name="fk_mdl_deployment_machine_id_bas_machine", ondelete="CASCADE"),
        nullable=False,
    )
    model_card_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("mdl_card.model_id", name="fk_mdl_deployment_model_card_id_mdl_card", ondelete="CASCADE"),
        nullable=False,
    )
    service_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("mdl_service.service_id", name="fk_mdl_deployment_service_id_mdl_service", ondelete="CASCADE"),
        nullable=False,
    )
    startup_params: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    agent_state: Mapped[str] = mapped_column(String(16), nullable=False, default="unregistered")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
