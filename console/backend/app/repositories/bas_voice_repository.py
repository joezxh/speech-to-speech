from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.bas_voice import BasVoice


class BasVoiceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, voice_id: str) -> BasVoice | None:
        return self.session.get(BasVoice, voice_id)

    def by_name(self, name: str) -> BasVoice | None:
        """Case-insensitive: SQLite's UNIQUE compares bytes, so `Jiajia` and
        `jiajia` would both be accepted by the constraint alone (§11.2)."""
        return self.session.scalar(select(BasVoice).where(func.lower(BasVoice.name) == name.lower()))

    def list(
        self,
        *,
        backend: str = "",
        source: str = "",
        status: str = "",
        q: str = "",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[BasVoice], int]:
        stmt = select(BasVoice)
        if backend:
            stmt = stmt.where(BasVoice.backend == backend)
        if source:
            stmt = stmt.where(BasVoice.source == source)
        if status:
            stmt = stmt.where(BasVoice.status == status)
        if q:
            pattern = f"%{q.lower()}%"
            stmt = stmt.where(or_(func.lower(BasVoice.name).like(pattern), func.lower(BasVoice.id).like(pattern)))
        total = self.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = self.session.scalars(
            stmt.order_by(BasVoice.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        ).all()
        return list(rows), int(total)

    def add(self, row: BasVoice) -> BasVoice:
        self.session.add(row)
        self.session.commit()
        self.session.refresh(row)
        return row

    def save(self, row: BasVoice) -> BasVoice:
        self.session.add(row)
        self.session.commit()
        self.session.refresh(row)
        return row

    def remove(self, row: BasVoice) -> None:
        self.session.delete(row)
        self.session.commit()
