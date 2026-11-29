from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class PipelineDraft(Base):
    """One full-document v2 draft per profile (spec §8.4, R3).

    Unlike ``param_draft`` (a flat key/value patch), this stores the entire v2
    document so the topology editor can diff node additions, backend swaps and
    setting changes as a unit. ``revision`` is the draft's own optimistic-lock
    counter: every successful ``PUT /draft`` increments it, and a stale
    ``draft_revision`` is refused with 409 instead of silently overwriting
    another operator's edits.
    """

    __tablename__ = "pipeline_draft"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    profile: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    base_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    document: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    updated_by: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
