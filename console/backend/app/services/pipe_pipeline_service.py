"""统一管线表行服务（设计 2026-12-01 §5.3）。

草稿读写走 :mod:`app.repositories.pipe_draft_repository` 的适配层（对外契约
不变）；本模块负责管理页的行查询投影（管线 Tab / 模板 Tab 的数据源）：

- ``list_rows``：非模板行（每 profile 一条）+ 最新发布版本 + 关联机器数；
- ``get_row``：按 id 取行（模板/非模板均可，编辑器 ``pipeline_id`` 定位）。
- ``save_as_template`` / ``apply_draft``：另存为模板 / 用作草稿（Task 4）。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.cfg_version import CfgVersion
from app.models.pipe_pipeline import PipePipeline
from app.services.pipe_template_service import (
    machines_resolving_to_profiles,
    node_count,
)


def get_row(db: Session, pipeline_id: int) -> PipePipeline:
    row = db.get(PipePipeline, pipeline_id)
    if row is None:
        raise ApiError("not_found", f"pipeline row {pipeline_id} does not exist", 404)
    return row


def list_rows(db: Session, *, is_template: bool = False) -> list[dict[str, Any]]:
    rows = (
        db.scalars(
            select(PipePipeline)
            .where(PipePipeline.is_template.is_(is_template))
            .order_by(PipePipeline.id)
        )
        .all()
    )
    return [_row_summary(db, row) for row in rows]


def _row_summary(db: Session, row: PipePipeline) -> dict[str, Any]:
    published = db.scalar(
        select(CfgVersion)
        .where(CfgVersion.profile == row.profile)
        .order_by(CfgVersion.version.desc())
    ) if row.profile else None
    machines = machines_resolving_to_profiles(db, {row.profile}) if row.profile else []
    return {
        "id": row.id,
        "name": row.name,
        "profile": row.profile,
        "isTemplate": row.is_template,
        "templateId": row.template_id,
        "schemaVersion": row.schema_version,
        "revision": row.revision,
        "nodeCount": node_count(row.document),
        "published": (
            {
                "version": published.version,
                "status": published.status,
                "createdAt": published.created_at.isoformat() if published.created_at else None,
            }
            if published
            else None
        ),
        "machineCount": len(machines),
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }


def row_detail(db: Session, pipeline_id: int) -> dict[str, Any]:
    row = get_row(db, pipeline_id)
    return {**_row_summary(db, row), "document": row.document or {}}
