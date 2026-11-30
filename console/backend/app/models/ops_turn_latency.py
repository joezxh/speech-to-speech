from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class OpsTurnLatency(Base):
    """A rebuildable index over `TURN_LATENCY` log lines, not a ledger.

    Dropping this table and replaying `pipeline-stdout.log` restores it exactly
    (§3.9.4), which is why it stores milliseconds and nothing derived: rates and
    percentiles are computed per request, so a change of definition never needs
    a migration.
    """

    __tablename__ = "ops_turn_latency"

    response_key: Mapped[str] = mapped_column(String(96), primary_key=True)
    turn_revision: Mapped[int] = mapped_column(Integer, primary_key=True, default=0)
    turn_id: Mapped[str | None] = mapped_column(String(96), nullable=True)
    source: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    smart_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    e2e_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stt_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    llm_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tts_ttfa_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    vad_decision_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    hold_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 迁移 0004 建了 ix_turn_latency_logged_at；模型需声明同名索引，
    # 否则 alembic check 会把它当成「待删除索引」的漂移。
    logged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    raw_offset: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 0010 扩列：既有表没有机器维度，per-machine TTFT 无处落（spec §7.1）。
    # 重建语义收窄为「重放只还原本机行」：agent 上报行的 raw_offset 恒 0，
    # 远端行的 machine_id 非空、删表即失，由 agent 下一窗口重新上报补回。
    machine_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("bas_machine.machine_id", name="fk_ops_turn_latency_machine_id_bas_machine", ondelete="SET NULL"),
        nullable=True,
    )
    instance_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("bas_instance.instance_id", name="fk_ops_turn_latency_instance_id_bas_instance", ondelete="SET NULL"),
        nullable=True,
    )
    audio_duration_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
