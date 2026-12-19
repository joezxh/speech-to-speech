"""管线模板服务（设计 2026-12-01 §5.3）。

操作对象是统一管线表 ``pipe_pipeline`` 中 ``is_template=True`` 的行；
非模板行（profile 行）由 :mod:`app.repositories.pipe_draft_repository` 的
适配层与 :mod:`app.services.pipe_pipeline_service` 负责。

约定：
- 模板 name 全表唯一（409 ``NAME_CONFLICT``）；
- 更新走 revision CAS（409 ``REVISION_CONFLICT``）；
- 删除守卫：任何非模板行的 ``template_id`` 引用都拒绝（409 ``TEMPLATE_IN_USE``）；
- 校验复用三级降级：模板行无 profile，用默认 profile（prod）作 environ
  上下文，engine 档通过只对该 profile 环境有 advisory 意义。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.bas_machine import BasMachine
from app.models.pipe_binding import CfgPipelineTemplateModel, CfgPipelineTemplateService
from app.models.pipe_pipeline import CfgPipelineInstance
from app.services import (
    pipe_binding_service,
    pipe_document_service,
    pipe_validate_service,
    renderer_service,
)

DEFAULT_VALIDATE_PROFILE = "prod"


def machines_resolving_to_profiles(db: Session, profiles: set[str] | list[str]) -> list[BasMachine]:
    """经回落链解析到给定 profile 集合的机器（关联展示/引用计数的推导源）。"""
    from app.services.agent_config_service import resolve_machine_profile  # noqa: PLC0415

    wanted = set(profiles)
    machines = db.scalars(select(BasMachine).order_by(BasMachine.machine_id)).all()
    return [m for m in machines if resolve_machine_profile(db, m) in wanted]


def _row(db: Session, template_id: int) -> CfgPipelineInstance:
    row = db.get(CfgPipelineInstance, template_id)
    if row is None or not row.is_template:
        raise ApiError("not_found", f"pipeline template {template_id} does not exist", 404)
    return row


def node_count(document: dict[str, Any] | None) -> int:
    if not document:
        return 0
    return len(document.get("nodes") or {}) + len(document.get("blocks") or {})


def usage_summary(db: Session, template_id: int) -> dict[str, Any]:
    """引用摘要（推导值）：非模板行的 template_id → profile → 机器数。

    版本台账已移除，引用直接取当前管线行；没有 lastPublishedAt。
    """
    rows = (
        db.scalars(
            select(CfgPipelineInstance).where(
                CfgPipelineInstance.is_template.is_(False),
                CfgPipelineInstance.template_id == template_id,
            )
        )
        .all()
    )
    profiles = sorted({row.profile for row in rows if row.profile})
    machines = machines_resolving_to_profiles(db, profiles)
    return {
        "referencedVersions": 0,
        "profiles": profiles,
        "machineCount": len(machines),
        "lastPublishedAt": None,
    }


def _summary(db: Session, row: CfgPipelineInstance) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description or "",
        "schemaVersion": row.schema_version,
        "scene": row.scene,
        "revision": row.revision,
        "nodeCount": node_count(row.document),
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
        "usage": usage_summary(db, row.id),
    }


def list_templates(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(CfgPipelineInstance)
        .where(CfgPipelineInstance.is_template.is_(True))
        .order_by(CfgPipelineInstance.id)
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
    scene: str | None = None,
) -> dict[str, Any]:
    normalized = pipe_document_service.normalize_document(document)
    existing = db.scalar(select(CfgPipelineInstance).where(CfgPipelineInstance.name == name))
    if existing is not None:
        raise ApiError("name_conflict", f"pipeline template {name} already exists", 409)
    row = CfgPipelineInstance(
        name=name,
        description=description,
        is_template=True,
        template_id=None,
        profile=None,
        schema_version=int(normalized.get("schema_version", schema_version)),
        scene=scene,
        base_version=None,
        revision=1,
        document=normalized,
        created_by=actor,
        updated_by=actor,
    )
    db.add(row)
    pipe_binding_service.sync_bindings(db, row)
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
    scene: str | None = None,
) -> dict[str, Any]:
    row = _row(db, template_id)
    if row.revision != revision:
        raise ApiError(
            "revision_conflict",
            "the template was modified concurrently; reload and retry",
            409,
            detail=[{"expected": revision, "current": row.revision}],
        )
    dup = db.scalar(select(CfgPipelineInstance).where(CfgPipelineInstance.name == name))
    if dup is not None and dup.id != row.id:
        raise ApiError("name_conflict", f"pipeline template {name} already exists", 409)
    normalized = pipe_document_service.normalize_document(document)
    row.name = name
    row.description = description
    row.schema_version = int(normalized.get("schema_version", row.schema_version))
    row.scene = scene
    row.document = normalized
    row.revision += 1
    row.updated_by = actor
    pipe_binding_service.sync_bindings(db, row)
    db.commit()
    db.refresh(row)
    return _summary(db, row)


def delete_template(db: Session, template_id: int, actor: str) -> dict[str, Any]:
    row = _row(db, template_id)
    used = db.scalars(
        select(CfgPipelineInstance).where(
            CfgPipelineInstance.is_template.is_(False),
            CfgPipelineInstance.template_id == template_id,
        )
    ).all()
    if used:
        profiles = sorted({r.profile for r in used if r.profile})
        raise ApiError(
            "template_in_use",
            f"pipeline template {row.name} is referenced by pipeline rows",
            409,
            detail=[
                {
                    "profiles": profiles,
                    "guide": "switch those pipelines to another source before deleting this template",
                }
            ],
        )
    pipe_binding_service.delete_bindings(db, template_id)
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


def save_as_template(
    db: Session,
    pipeline_id: int,
    *,
    name: str,
    description: str,
    actor: str,
) -> dict[str, Any]:
    """非模板行"另存为模板"（§5.3）：复制 document 生成 is_template 新行。

    原行不动（template_id/profile 语义保持）；name 全表唯一，冲突 409。
    """
    row = db.get(CfgPipelineInstance, pipeline_id)
    if row is None or row.is_template:
        raise ApiError("not_found", f"pipeline row {pipeline_id} does not exist", 404)
    existing = db.scalar(select(CfgPipelineInstance).where(CfgPipelineInstance.name == name))
    if existing is not None:
        raise ApiError("name_conflict", f"pipeline template {name} already exists", 409)
    tpl = CfgPipelineInstance(
        name=name,
        description=description or row.name,
        is_template=True,
        template_id=None,
        profile=None,
        schema_version=row.schema_version,
        base_version=None,
        revision=1,
        document=row.document,
        created_by=actor,
        updated_by=actor,
    )
    db.add(tpl)
    pipe_binding_service.sync_bindings(db, tpl)
    db.commit()
    db.refresh(tpl)
    return _summary(db, tpl)


def apply_draft(db: Session, template_id: int, *, profile: str, actor: str) -> dict[str, Any]:
    """模板"用作草稿"：document 写入目标 profile 非模板行并回填 template_id。

    schema 不一致 → 409 ``SCHEMA_MISMATCH``（引导走既有 upgrade/preview lift
    v1→v2 后再应用），不原样写入。
    """
    tpl = _row(db, template_id)
    row = db.scalar(
        select(CfgPipelineInstance).where(
            CfgPipelineInstance.profile == profile,
            CfgPipelineInstance.is_template.is_(False),
        )
    )
    if row is None:
        raise ApiError("not_found", f"no pipeline row for profile {profile}", 404)
    if tpl.schema_version != row.schema_version:
        raise ApiError(
            "schema_mismatch",
            f"template is v{tpl.schema_version} but the {profile} draft is v{row.schema_version};"
            " upgrade the draft schema first (v1 → v2)",
            409,
            detail=[{"templateSchema": tpl.schema_version, "draftSchema": row.schema_version}],
        )
    row.document = tpl.document
    row.template_id = tpl.id
    row.updated_by = actor
    # P1-1：同步复制模型/服务绑定与能力快照，避免 apply-draft 后绑定丢失。
    pipe_binding_service.delete_bindings(db, row.id)
    for src in db.scalars(select(CfgPipelineTemplateModel).where(CfgPipelineTemplateModel.pipeline_id == tpl.id)):
        db.add(CfgPipelineTemplateModel(
            pipeline_id=row.id, block_id=src.block_id, kind=src.kind,
            backend_name=src.backend_name, model_id=src.model_id,
            params=src.params, recommended=src.recommended,
            capability_snapshot=src.capability_snapshot,
            model_metadata_version=src.model_metadata_version,
            status=src.status,
        ))
    for src in db.scalars(select(CfgPipelineTemplateService).where(CfgPipelineTemplateService.pipeline_id == tpl.id)):
        db.add(CfgPipelineTemplateService(
            pipeline_id=row.id, target=src.target, service_id=src.service_id,
            params=src.params, recommended=src.recommended,
        ))
    # 复审 P2：递增 revision，否则持有旧 revision 的并发编辑者 PUT 仍会
    # 以 CAS 相等命中并悄悄覆盖刚应用的模板（草稿 CAS 以 revision 相等为准）。
    row.revision = (row.revision or 0) + 1
    db.commit()
    db.refresh(row)
    return _row_summary(db, row)


def _row_summary(db: Session, row: CfgPipelineInstance) -> dict[str, Any]:
    """非模板行的发布态摘要（apply-draft 响应用）。"""
    from app.services.pipe_pipeline_service import _row_summary  # noqa: PLC0415

    return _row_summary(db, row)
