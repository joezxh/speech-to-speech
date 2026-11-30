from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class PipeDraft(Base):
    """One full-document v2 draft per profile (spec §8.4, R3).

    One row per profile holds both the full v2 ``document`` (topology editor)
    and the pending flat key/value ``patch`` folded in from the former
    ``param_draft`` table (merged 2026-11-29). ``revision`` is the draft's own
    optimistic-lock counter: every successful ``PUT /draft`` increments it, and
    a stale ``draft_revision`` is refused with 409 instead of silently
    overwriting another operator's edits.
    """

    __tablename__ = "pipe_draft"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    profile: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    base_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    document: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # 原 param_draft.patch 合并入此列（2026-11-29）：未提交的扁平参数补丁。
    patch: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    updated_by: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
