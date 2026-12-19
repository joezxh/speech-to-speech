"""字典表仓储：只读下拉查询 + 管理端分页 CRUD。默认排除软删与停用行。"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.metadata_dictionary import CATEGORIES, MetadataDictionary


class MetadataDictionaryRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def _filters(self, *, category, locale, model_id, q, include_deleted, include_disabled):
        clauses = []
        if not include_deleted:
            clauses.append(MetadataDictionary.is_deleted.is_(False))
        if not include_disabled:
            clauses.append(MetadataDictionary.enabled.is_(True))
        if category is not None:
            if category not in CATEGORIES:
                raise ValueError(f"unknown category {category!r}")
            clauses.append(MetadataDictionary.category == category)
        if locale is not None:
            clauses.append(MetadataDictionary.locale == locale)
        if model_id is not None:
            clauses.append(MetadataDictionary.model_id == model_id)
        if q:
            like = f"%{q}%"
            clauses.append(
                or_(
                    MetadataDictionary.code.ilike(like),
                    MetadataDictionary.label.ilike(like),
                    MetadataDictionary.description.ilike(like),
                )
            )
        return clauses

    def list_rows(
        self,
        *,
        category: str | None = None,
        locale: str | None = None,
        model_id: str | None = None,
        q: str | None = None,
        include_deleted: bool = False,
        include_disabled: bool = False,
        offset: int = 0,
        limit: int | None = None,
    ) -> list[MetadataDictionary]:
        stmt = select(MetadataDictionary).where(
            *self._filters(
                category=category,
                locale=locale,
                model_id=model_id,
                q=q,
                include_deleted=include_deleted,
                include_disabled=include_disabled,
            )
        )
        stmt = stmt.order_by(
            MetadataDictionary.category,
            MetadataDictionary.sort_order,
            MetadataDictionary.code,
            MetadataDictionary.locale,
            MetadataDictionary.model_id,
        ).offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
        return list(self.session.scalars(stmt).all())

    def count(
        self,
        *,
        category: str | None = None,
        locale: str | None = None,
        model_id: str | None = None,
        q: str | None = None,
        include_deleted: bool = False,
        include_disabled: bool = False,
    ) -> int:
        stmt = select(func.count()).select_from(MetadataDictionary).where(
            *self._filters(
                category=category,
                locale=locale,
                model_id=model_id,
                q=q,
                include_deleted=include_deleted,
                include_disabled=include_disabled,
            )
        )
        return int(self.session.scalar(stmt) or 0)

    def get(self, row_id: int) -> MetadataDictionary | None:
        return self.session.get(MetadataDictionary, row_id)

    def find_conflict(
        self,
        *,
        category: str,
        code: str,
        locale: str,
        model_id: str = "",
        exclude_id: int | None = None,
    ) -> MetadataDictionary | None:
        """查同 (category, code, locale, model_id) 条目（**含软删行**），供唯一性冲突检测。"""
        clauses = [
            MetadataDictionary.category == category,
            MetadataDictionary.code == code,
            MetadataDictionary.locale == locale,
            MetadataDictionary.model_id == model_id,
        ]
        if exclude_id is not None:
            clauses.append(MetadataDictionary.id != exclude_id)
        return self.session.scalar(select(MetadataDictionary).where(*clauses).limit(1))

    def add(self, row: MetadataDictionary) -> MetadataDictionary:
        self.session.add(row)
        self.session.commit()
        self.session.refresh(row)
        return row

    def commit(self, row: MetadataDictionary) -> MetadataDictionary:
        self.session.commit()
        self.session.refresh(row)
        return row

    def soft_delete(self, row: MetadataDictionary) -> None:
        row.is_deleted = True
        row.deleted_at = datetime.now(timezone.utc)
        self.commit(row)
