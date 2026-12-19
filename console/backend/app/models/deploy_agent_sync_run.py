"""每次 Agent 同步的关联映射与校验结果快照。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class OpsAgentSyncRun(Base):
    __tablename__ = "ops_agent_sync_run"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    machine_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(
            "bas_machine.machine_id",
            name="fk_deploy_agent_sync_run_machine_id_bas_machine",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ok")
    actor: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    summary: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    associations: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    missing: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    degraded: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    errors: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (Index("ix_deploy_agent_sync_run_machine_id", "machine_id"),)

# 兼容旧导入名；物理表与运行时统一使用新模块前缀模型。
DeployAgentSyncRun = OpsAgentSyncRun
