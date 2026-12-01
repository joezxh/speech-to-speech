"""管线模板端点（设计 2026-12-01 §5.3；console:pipeline-template:* 权限码）。

操作对象是统一管线表 ``pipe_pipeline`` 的 ``is_template=True`` 行。
路由顺序注意：``/validate`` 必须声明在 ``/{template_id}`` 之前。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core.errors import ApiError
from app.core.permissions import require_permission
from app.core.security import CurrentUser
from app.deps import DbSession
from app.schemas.common import ok
from app.services import pipe_template_service

router = APIRouter(prefix="/api/v1/pipeline/templates", tags=["pipeline"])


class PipeTemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str = ""
    document: dict
    schemaVersion: int = 2


class PipeTemplateUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str = ""
    document: dict
    revision: int


class PipeTemplateValidate(BaseModel):
    document: dict


class PipeApplyDraft(BaseModel):
    profile: str = Field(min_length=1, max_length=64)


@router.get("")
def list_pipe_templates(
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:pipeline-template:query")),
):
    return ok(pipe_template_service.list_templates(db))


@router.post("/validate")
def validate_pipe_template_document(
    payload: PipeTemplateValidate,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:pipeline-template:write")),
):
    return ok(pipe_template_service.validate_template_document(db, payload.document))


@router.get("/{template_id}")
def get_pipe_template(
    template_id: int,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:pipeline-template:query")),
):
    return ok(pipe_template_service.get_template(db, template_id))


@router.post("")
def create_pipe_template(
    payload: PipeTemplateCreate,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:pipeline-template:write")),
):
    return ok(
        pipe_template_service.create_template(
            db,
            name=payload.name,
            description=payload.description,
            document=payload.document,
            schema_version=payload.schemaVersion,
            actor=user.username,
        )
    )


@router.put("/{template_id}")
def update_pipe_template(
    template_id: int,
    payload: PipeTemplateUpdate,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:pipeline-template:write")),
):
    return ok(
        pipe_template_service.update_template(
            db,
            template_id,
            name=payload.name,
            description=payload.description,
            document=payload.document,
            revision=payload.revision,
            actor=user.username,
        )
    )


@router.post("/{template_id}/apply-draft")
def apply_pipe_template_draft(
    template_id: int,
    payload: PipeApplyDraft,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:pipeline-template:write")),
):
    """模板"用作草稿"：写入目标 profile 非模板行并回填 template_id。"""
    return ok(
        pipe_template_service.apply_draft(
            db, template_id, profile=payload.profile, actor=user.username
        )
    )


@router.delete("/{template_id}")
def delete_pipe_template(
    template_id: int,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:pipeline-template:write")),
):
    return ok(pipe_template_service.delete_template(db, template_id, actor=user.username))
