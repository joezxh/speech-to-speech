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
from app.services import pipe_binding_service, pipe_template_service

router = APIRouter(prefix="/api/v1/pipeline/templates", tags=["pipeline"])


class PipeTemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str = ""
    document: dict
    schemaVersion: int = 2
    scene: str | None = Field(default=None, max_length=32)


class PipeTemplateUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str = ""
    document: dict
    revision: int
    scene: str | None = Field(default=None, max_length=32)


class PipeTemplateValidate(BaseModel):
    document: dict


class PipeApplyDraft(BaseModel):
    profile: str = Field(min_length=1, max_length=64)


class PipeModelBindingPut(BaseModel):
    modelId: str | None = None
    params: dict = Field(default_factory=dict)
    revision: int


class PipeServiceBindingPut(BaseModel):
    serviceId: str | None = None
    params: dict = Field(default_factory=dict)


class PipeApplyRecommended(BaseModel):
    ctx: str = Field(min_length=1, max_length=160)
    revision: int | None = None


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
            scene=payload.scene,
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
            scene=payload.scene,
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


@router.get("/{template_id}/bindings")
def get_pipe_template_bindings(
    template_id: int,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:pipeline-template:query")),
):
    """模板工作台：模型/服务绑定 + 推荐参数 + 全局参数目录（一次取齐）。"""
    return ok(pipe_binding_service.get_bindings(db, template_id))


@router.put("/{template_id}/bindings/models/{block_id}")
def put_pipe_model_binding(
    template_id: int,
    block_id: str,
    payload: PipeModelBindingPut,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:pipeline-template:write")),
):
    """模型绑定：params 回写文档 settings，revision CAS 递增。"""
    return ok(
        pipe_binding_service.put_model_binding(
            db,
            template_id,
            block_id,
            model_id=payload.modelId,
            params=payload.params,
            revision=payload.revision,
            actor=user.username,
        )
    )


@router.put("/{template_id}/bindings/services/{target}")
def put_pipe_service_binding(
    template_id: int,
    target: str,
    payload: PipeServiceBindingPut,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:pipeline-template:write")),
):
    """服务绑定：params 独立于文档存储，不触发 revision。"""
    return ok(
        pipe_binding_service.put_service_binding(
            db,
            template_id,
            target,
            service_id=payload.serviceId,
            params=payload.params,
            actor=user.username,
        )
    )


@router.post("/{template_id}/bindings/apply-recommended")
def apply_pipe_recommended(
    template_id: int,
    payload: PipeApplyRecommended,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:pipeline-template:write")),
):
    """一键应用推荐：model:<bid>|model:*|service:<target>|service:*|global:*。"""
    return ok(
        pipe_binding_service.apply_recommended(
            db,
            template_id,
            payload.ctx,
            revision=payload.revision,
            actor=user.username,
        )
    )


@router.delete("/{template_id}")
def delete_pipe_template(
    template_id: int,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:pipeline-template:write")),
):
    return ok(pipe_template_service.delete_template(db, template_id, actor=user.username))
