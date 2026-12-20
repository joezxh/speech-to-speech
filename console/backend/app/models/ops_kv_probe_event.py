from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, Float, Index, Integer, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class OpsKVProbeEvent(Base):
    """A rebuildable index over `KV_PROBE` log lines, not a ledger.

    与 `OpsTurnLatency` 同一语义：删表后重放 `pipeline-stdout.log` 即可完整
    恢复。列只做检索/聚合需要的扁平化字段，完整原始事件保存在 `payload`
    （JSON，sqlite/postgresql 均可用）；分位数等派生指标在查询时计算。
    """

    __tablename__ = "ops_kv_probe_event"
    __table_args__ = (
        # 显式命名，与迁移 0059 的 op.create_index 完全一致，避免 alembic
        # check 把命名约定生成的名字当成漂移。
        Index("ix_ops_kv_probe_event_ts", "ts"),
        Index("ix_ops_kv_probe_event_session_id", "session_id"),
        Index("ix_ops_kv_probe_event_event_type", "event_type"),
        Index("ix_ops_kv_probe_event_session_ts", "session_id", "ts"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    # 引擎事件时间（UTC）；取自 payload.ts 或日志行首时间戳。
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    session_id: Mapped[str] = mapped_column(String(128), nullable=False)
    turn_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="engine", server_default="engine")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    lcp_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lcp_kept: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lcp_tail: Mapped[int | None] = mapped_column(Integer, nullable=True)
    n_reused: Mapped[int | None] = mapped_column(Integer, nullable=True)
    n_decoded: Mapped[int | None] = mapped_column(Integer, nullable=True)
    probe_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    decision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    # 完整原始 KV_PROBE JSON；None 仅在理论上出现（indexer 总是写入 dict）。
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        server_default=func.now(),
    )
