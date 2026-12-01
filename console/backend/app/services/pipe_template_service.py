"""管线模板服务（设计 2026-12-01 §5.3）。

操作对象是统一管线表 ``pipe_pipeline`` 中 ``is_template=True`` 的行；
非模板行（profile 行）由 :mod:`app.repositories.pipe_draft_repository` 的
适配层与 :mod:`app.services.pipe_pipeline_service` 负责。

约定：
- 模板 name 全表唯一（409 ``NAME_CONFLICT``）；
- 更新走 revision CAS（409 ``REVISION_CONFLICT``）；
- 删除守卫从严：任何状态的 ``cfg_version.source_template_id`` 引用都拒绝
  （409 ``TEMPLATE_IN_USE``），保证已发布配置永远可溯源到模板；
- 校验复用三级降级：模板行无 profile，用默认 profile（prod）作 environ
  上下文，engine 档通过只对该 profile 环境有 advisory 意义。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.cfg_version import CfgVersion
from app.models.pipe_pipeline import PipePipeline
from app.services import pipe_document_service, pipe_validate_service, renderer_service

DEFAULT_VALIDATE_PROFILE = "prod"


def _row(db: Session, template_id: int) -> PipePipeline:
    row = db.get(PipePipeline, template_id)
    if row is None or not row.is_template:
        raise ApiError("not_found", f"pipeline template {template_id} does not exist", 404)
    return row


def node_count(document: dict[str, Any] | None) -> int:
    if not document:
        return 0
    return len(document.get("nodes") or {}) + len(document.get("blocks") or {})


def usage_summary(db: Session, template_id: int) -> dict[str, Any]:
    """引用摘要（推导值）：引用的发布版本 → profile → 经回落链反推机器数。

    machine_count 的回落链解析在 ``agent_config_service.resolve_machine_profile``
    落地后接入（Task 4/6）；本任务先返回 0 占位。
    """
    versions = (
        db.scalars(
            select(CfgVersion)
            .where(CfgVersion.source_template_id == template_id)
            .order_by(CfgVersion.created_at.desc())
        )
        .all()
    )
    profiles = sorted({v.profile for v in versions})
    last = versions[0] if versions else None
    return {
        "referencedVersions": len(versions),
        "profiles": profiles,
        "machineCount": 0,
        "lastPublishedAt": last.created_at.isoformat() if last else None,
    }


def _summary(db: Session, row: PipePipeline) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description or "",
        "schemaVersion": row.schema_version,
        "revision": row.revision,
        "nodeCount": node_count(row.document),
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
        "usage": usage_summary(db, row.id),
    }


def list_templates(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(PipePipeline).where(PipePipeline.is_template.is_(True)).order_by(PipePipeline.id)
    ).all()
    return [_summary(db, row) for row in rows]


def get_template(db: Session, template_id: int) -> dict[str, Any]:
    row = _row(db, template_id)
    return {**_summary(db, row), "document": row.document or {}}


def create_template(
    db: Session,
    *,
    name: str,
    description: str,
    document: dict[str, Any],
    schema_version: int,
    actor: str,
) -> dict[str, Any]:
    normalized = pipe_document_service.normalize_document(document)
    existing = db.scalar(select(PipePipeline).where(PipePipeline.name == name))
    if existing is not None:
        raise ApiError("name_conflict", f"pipeline template {name} already exists", 409)
    row = PipePipeline(
        name=name,
        description=description,
        is_template=True,
        template_id=None,
        profile=None,
        schema_version=int(normalized.get("schema_version", schema_version)),
        base_version=None,
        revision=1,
        document=normalized,
        created_by=actor,
        updated_by=actor,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _summary(db, row)


def update_template(
    db: Session,
    template_id: int,
    *,
    name: str,
    description: str,
    document: dict[str, Any],
    revision: int,
    actor: str,
) -> dict[str, Any]:
    row = _row(db, template_id)
    if row.revision != revision:
        raise ApiError(
            "revision_conflict",
            "the template was modified concurrently; reload and retry",
            409,
            detail=[{"expected": revision, "current": row.revision}],
        )
    dup = db.scalar(select(PipePipeline).where(PipePipeline.name == name))
    if dup is not None and dup.id != row.id:
        raise ApiError("name_conflict", f"pipeline template {name} already exists", 409)
    normalized = pipe_document_service.normalize_document(document)
    row.name = name
    row.description = description
    row.schema_version = int(normalized.get("schema_version", row.schema_version))
    row.document = normalized
    row.revision += 1
    row.updated_by = actor
    db.commit()
    db.refresh(row)
    return _summary(db, row)


def delete_template(db: Session, template_id: int, actor: str) -> dict[str, Any]:
    row = _row(db, template_id)
    versions = (
        db.scalars(
            select(CfgVersion).where(CfgVersion.source_template_id == template_id)
        )
        .all()
    )
    if versions:
        # 从严口径：任何状态（live/publishing/失败/rolled_back）的引用都阻止删除。
        raise ApiError(
            "template_in_use",
            f"pipeline template {row.name} is referenced by published versions",
            409,
            detail=[
                {
                    "versions": [
                        {"version": v.version, "profile": v.profile, "status": v.status}
                        for v in versions
                    ],
                    "guide": "release new versions from a different source (direct edit or another template); deletion becomes available once nothing references it",
                }
            ],
        )
    db.delete(row)
    db.commit()
    return {"deleted": row.id, "name": row.name, "by": actor}


def validate_template_document(
    db: Session, document: dict[str, Any]
) -> dict[str, Any]:
    """保存前服务端必校验；模板行无 profile，用默认 profile 作 environ 上下文。"""
    normalized = pipe_document_service.normalize_document(document)
    text = renderer_service.dump_yaml(normalized)
    result = pipe_validate_service.validate(DEFAULT_VALIDATE_PROFILE, text)
    result["profileUsed"] = DEFAULT_VALIDATE_PROFILE
    return result
