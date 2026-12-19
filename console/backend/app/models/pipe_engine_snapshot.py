"""每台机器最近一次 agent 上报的引擎快照（目录/运行图/运行信息）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class OpsEngineSnapshot(Base):
    __tablename__ = "ops_engine_snapshot"
    __table_args__ = (UniqueConstraint("machine_id", name="uq_pipeline_snapshot_machine"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    machine_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("bas_machine.machine_id", name="fk_pipe_engine_snapshot_machine_id_bas_machine", ondelete="CASCADE"),
        nullable=False,
    )
    pipeline_version: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    generated_at: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    digest: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    catalog: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    graph: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    engine_info: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # 原 model_report 摘要字段合并入此表（2026-11-29）。
    payload_digest: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="ok")
    reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

# 兼容旧导入名；物理表与运行时统一使用新模块前缀模型。
PipeEngineSnapshot = OpsEngineSnapshot
