"""控制台工具数据的读写（原型「会话工具」页）。"""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.tool_definition import ToolCalendarEvent, ToolDefinition


class ToolDefinitionRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list(self, *, q: str = "") -> list[ToolDefinition]:
        stmt = select(ToolDefinition).order_by(ToolDefinition.updated_at.desc())
        if q:
            like = f"%{q}%"
            stmt = stmt.where(
                or_(ToolDefinition.name.like(like), ToolDefinition.description.like(like), ToolDefinition.id.like(like))
            )
        return list(self.session.scalars(stmt))

    def get(self, tool_id: str) -> ToolDefinition | None:
        return self.session.get(ToolDefinition, tool_id)

    def get_by_name(self, name: str) -> ToolDefinition | None:
        return self.session.scalar(select(ToolDefinition).where(ToolDefinition.name == name))

    def create(self, *, row: ToolDefinition) -> ToolDefinition:
        self.session.add(row)
        self.session.commit()
        self.session.refresh(row)
        return row

    def delete(self, tool_id: str) -> bool:
        row = self.get(tool_id)
        if row is None:
            return False
        self.session.delete(row)
        self.session.commit()
        return True

    def list_events(self, *, owner: str) -> list[ToolCalendarEvent]:
        stmt = select(ToolCalendarEvent).where(ToolCalendarEvent.owner == owner).order_by(ToolCalendarEvent.start_at)
        return list(self.session.scalars(stmt))

    def get_event(self, event_id: int, *, owner: str) -> ToolCalendarEvent | None:
        row = self.session.get(ToolCalendarEvent, event_id)
        return row if row is not None and row.owner == owner else None

    def create_event(self, *, row: ToolCalendarEvent) -> ToolCalendarEvent:
        self.session.add(row)
        self.session.commit()
        self.session.refresh(row)
        return row

    def delete_event(self, event_id: int, *, owner: str) -> bool:
        row = self.get_event(event_id, owner=owner)
        if row is None:
            return False
        self.session.delete(row)
        self.session.commit()
        return True
