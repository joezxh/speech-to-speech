"""参数目录元数据读写（设计 2026-12-07 §3.4）。

两段字段不同（parameters 有 backend，console 有 env_name/minimum/maximum），
所以按 `source` 参数选模型，不做多态基类——两张表的列集合本就不该被强行对齐。

软删语义：默认查询排除 `is_deleted = TRUE`；唯一性冲突检测要**包含**软删行，
因为部分唯一索引（`WHERE is_deleted = FALSE`）允许软删行与活跃行同名，
服务层需要据此给出「已存在同名的已删除条目，可恢复」的 409。
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.meta_catalog import MetaCatalogConsoleEntry, MetaCatalogEntry

MODEL_BY_SOURCE = {
    "parameters": MetaCatalogEntry,
    "console": MetaCatalogConsoleEntry,
}


class MetaCatalogRepository:
    def __init__(self, session: Session, source: str) -> None:
        if source not in MODEL_BY_SOURCE:
            raise ValueError(f"unknown source {source!r}, expected one of {sorted(MODEL_BY_SOURCE)}")
        self.session = session
        self.source = source
        self.model = MODEL_BY_SOURCE[source]

    def _filters(self, *, stage, backend, exposure, q, include_deleted):
        clauses = []
        if not include_deleted:
            clauses.append(self.model.is_deleted.is_(False))
        if stage:
            clauses.append(self.model.stage == stage)
        if backend and self.source == "parameters":
            clauses.append(self.model.backend == backend)
        if exposure:
            clauses.append(self.model.exposure == exposure)
        if q:
            like = f"%{q}%"
            clauses.append(
                or_(
                    self.model.name.ilike(like),
                    self.model.what.ilike(like),
                    self.model.source_ref.ilike(like),
                )
            )
        return clauses

    def list(
        self,
        *,
        stage: str | None = None,
        backend: str | None = None,
        exposure: str | None = None,
        q: str | None = None,
        include_deleted: bool = False,
        offset: int = 0,
        limit: int | None = None,
    ):
        stmt = select(self.model).where(
            *self._filters(
                stage=stage,
                backend=backend,
                exposure=exposure,
                q=q,
                include_deleted=include_deleted,
            )
        )
        order = [self.model.stage, self.model.name]
        if self.source == "parameters":
            order.insert(1, self.model.backend)
        stmt = stmt.order_by(*order).offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
        return list(self.session.scalars(stmt).all())

    def count(
        self,
        *,
        stage: str | None = None,
        backend: str | None = None,
        exposure: str | None = None,
        q: str | None = None,
        include_deleted: bool = False,
    ) -> int:
        stmt = select(func.count()).select_from(self.model).where(
            *self._filters(
                stage=stage,
                backend=backend,
                exposure=exposure,
                q=q,
                include_deleted=include_deleted,
            )
        )
        return int(self.session.scalar(stmt) or 0)

    def get(self, row_id: int):
        return self.session.get(self.model, row_id)

    def find_conflict(
        self,
        *,
        stage: str,
        backend: str | None,
        name: str,
        exclude_id: int | None = None,
    ):
        """查同名条目（**含软删行**）；backend 仅 parameters 段参与比对。"""
        clauses = [self.model.stage == stage, self.model.name == name]
        if self.source == "parameters":
            clauses.append(
                self.model.backend.is_(None) if backend is None else self.model.backend == backend
            )
        if exclude_id is not None:
            clauses.append(self.model.id != exclude_id)
        return self.session.scalar(select(self.model).where(*clauses).limit(1))

    def add(self, row) -> None:
        self.session.add(row)
        self.session.commit()
        self.session.refresh(row)

    def commit(self, row) -> None:
        self.session.commit()
        self.session.refresh(row)

    def soft_delete(self, row) -> None:
        row.is_deleted = True
        row.deleted_at = datetime.now(timezone.utc)
        self.commit(row)

    def restore(self, row) -> None:
        row.is_deleted = False
        row.deleted_at = None
        self.commit(row)
