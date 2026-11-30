from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models.bas_cluster import BasCluster


class BasClusterRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_all(self) -> list[BasCluster]:
        # ORDER BY id：default（seed 行）恒在最前，前端回落依赖这个顺序（spec §5.1）。
        return list(self.session.scalars(select(BasCluster).order_by(BasCluster.id)))

    def get_by_name(self, name: str) -> BasCluster | None:
        return self.session.scalar(select(BasCluster).where(BasCluster.name == name))

    def count_registry_conflicts(self, registry: str, *, exclude_name: str = "") -> int:
        stmt = select(func.count()).select_from(BasCluster).where(BasCluster.registry == registry)
        if exclude_name:
            stmt = stmt.where(BasCluster.name != exclude_name)
        return int(self.session.scalar(stmt) or 0)

    def create(self, *, name: str, registry: str, policy: str, note: str, updated_by: str) -> BasCluster:
        row = BasCluster(name=name, registry=registry, policy=policy, note=note, updated_by=updated_by)
        self.session.add(row)
        self.session.commit()
        self.session.refresh(row)
        return row

    def update(self, row: BasCluster, *, registry: str, policy: str, note: str, updated_by: str) -> BasCluster:
        # name 永不变更（spec §4.1：编辑态名称禁用，PUT body 无 name）。
        row.registry, row.policy, row.note = registry, policy, note
        row.updated_by, row.updated_at = updated_by, utcnow()
        self.session.commit()
        self.session.refresh(row)
        return row

    def delete(self, row: BasCluster) -> None:
        self.session.delete(row)
        self.session.commit()