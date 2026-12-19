from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class SessTurnEvent(Base):
    """Archived turn frame from an engine's realtime metric stream (M5 §6.3).

    One row per SSE turn frame, keyed by (instance_id, seq). ``detail`` carries
    the frame payload; transcript text inside it is scrubbed at archive time by
    the metrics service when the instance's ``log_transcripts`` setting is off,
    so this table never silently becomes a transcript store.
    """

    __tablename__ = "sess_turn_event"

    # Integer PK (not BigInteger): SQLite only autoincrements INTEGER PRIMARY
    # KEY, and PostgreSQL renders Integer+autoincrement as SERIAL. seq below is
    # BigInteger because engine frame sequence numbers can exceed 2^31.
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    instance_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("bas_instance.instance_id", name="fk_pipe_turn_event_instance_id_bas_instance", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    conn_id: Mapped[str] = mapped_column(String(96), nullable=False, index=True)
    unit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    seq: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    ts_mono_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    ts_wall_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    turn_id: Mapped[str | None] = mapped_column(String(96), nullable=True, index=True)
    rev: Mapped[int | None] = mapped_column(Integer, nullable=True)
    node_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    response_key: Mapped[str | None] = mapped_column(String(96), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    reason: Mapped[str | None] = mapped_column(String(128), nullable=True)
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )

# 兼容旧导入名；物理表与运行时统一使用新模块前缀模型。
PipeTurnEvent = SessTurnEvent
