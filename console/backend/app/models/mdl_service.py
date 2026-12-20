"""服务注册与机器-模型关联（agent 自动采集，console 只存快照）。

契约（0060 对齐）：

- ``mdl_service`` 只描述“机器上的一个服务实例”，机器本地稳定身份为
  ``service_key``（agent 上报的 service_id / 本地键）；全局 ``service_id``
  仍保留唯一约束作为 console/命令通道使用的外部 ID。
- 模型关联统一收敛到 ``mdl_deployment``（一台机器 + 一个服务一行），
  ``mdl_service`` 不再持有 ``model_card_id``。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow

#: service.state 允许的生命周期状态（与 schemas/mdl_service.py 保持一致）。
SERVICE_STATES = ("registered", "draining")


class MdlService(Base):
    __tablename__ = "mdl_service"
    __table_args__ = (
        UniqueConstraint("service_id", name="uq_service_registry_id"),
        CheckConstraint(
            "port IS NULL OR (port >= 1 AND port <= 65535)",
            name="ck_mdl_service_port_range",
        ),
        CheckConstraint(
            "state IN ('registered', 'draining')",
            name="ck_mdl_service_state",
        ),
        Index("ix_mdl_service_machine_id", "machine_id"),
        Index("ix_mdl_service_kind", "kind"),
        Index("ix_mdl_service_state", "state"),
        Index("ix_mdl_service_machine_service_key", "machine_id", "service_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    service_id: Mapped[str] = mapped_column(String(128), nullable=False)
    #: 机器本地稳定身份键；缺省与 service_id 相同，用于 agent 幂等匹配。
    service_key: Mapped[str] = mapped_column(
        String(128), nullable=False, default="", server_default=""
    )
    #: 记录来源：manual / seed / agent。普通写接口不允许伪造。
    source: Mapped[str] = mapped_column(
        String(16), nullable=False, default="manual", server_default="manual"
    )
    machine_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("bas_machine.machine_id", name="fk_mdl_service_machine_id_bas_machine", ondelete="SET NULL"),
        nullable=True,
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="pipeline")
    engine: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    endpoint: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="registered")
    reg_info: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class MdlDeployment(Base):
    """机器 + 服务维度的模型部署快照（模型关系的唯一事实来源）。"""

    __tablename__ = "mdl_deployment"
    __table_args__ = (
        UniqueConstraint(
            "machine_id", "service_id", name="uq_mdl_deployment_machine_service"
        ),
        Index("ix_mdl_deployment_machine_id", "machine_id"),
        Index("ix_mdl_deployment_service_id", "service_id"),
        Index("ix_mdl_deployment_model_card_id", "model_card_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    machine_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("bas_machine.machine_id", name="fk_mdl_deployment_machine_id_bas_machine", ondelete="CASCADE"),
        nullable=False,
    )
    #: 已知模型卡片外键；未知模型字符串只写 model_name 并置空本列。
    model_card_id: Mapped[str | None] = mapped_column(
        String(128),
        ForeignKey("mdl_card.model_id", name="fk_mdl_deployment_model_card_id_mdl_card", ondelete="SET NULL"),
        nullable=True,
    )
    #: Agent/种子上报的原始模型字符串，未知模型时仍可展示。
    model_name: Mapped[str] = mapped_column(
        String(512), nullable=False, default="", server_default=""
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
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
        server_default=text("CURRENT_TIMESTAMP"),
    )
