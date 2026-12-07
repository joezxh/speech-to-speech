"""参数元数据 CRUD 接口（设计 2026-12-07 §3.4）。

读给所有登录用户（console:catalog:query），写仅管理员（console:catalog:write）。
写操作审计只记字段名不记值——沿用 `param_audit.fields` 的既有口径。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import PlainTextResponse

from app.core.errors import ApiError
from app.core.permissions import require_permission
from app.core.security import CurrentUser
from app.deps import DbSession
from app.repositories.ops_audit_repository import OpsAuditRepository
from app.schemas.common import ok
from app.schemas.meta_catalog import ConsoleEntryRequest, ParametersEntryRequest
from app.services import meta_catalog_service
from app.services.meta_catalog_service import MetaCatalogError

router = APIRouter(prefix="/api/v1/meta-catalog", tags=["meta-catalog"])

_REQUEST_MODEL = {"parameters": ParametersEntryRequest, "console": ConsoleEntryRequest}


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "")


def _payload(source: str, body: dict):
    model = _REQUEST_MODEL.get(source)
    if model is None:
        raise ApiError("invalid_parameter", f"unknown source {source!r}", 400)
    try:
        return model(**body)
    except Exception as exc:  # Pydantic 校验失败
        raise ApiError("invalid_request", str(exc), 400) from exc


@router.get("/entries")
def list_entries(
    db: DbSession,
    source: str = Query(...),
    stage: str | None = None,
    backend: str | None = None,
    exposure: str | None = None,
    q: str | None = None,
    include_deleted: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    user: CurrentUser = Depends(require_permission("console:catalog:query")),
):
    try:
        return ok(
            meta_catalog_service.list_page(
                db,
                source,
                stage=stage,
                backend=backend,
                exposure=exposure,
                q=q,
                include_deleted=include_deleted,
                page=page,
                page_size=page_size,
            )
        )
    except MetaCatalogError as exc:
        raise ApiError("invalid_parameter", str(exc), 400) from exc


@router.get("/entries/{row_id}")
def get_entry(
    row_id: int,
    db: DbSession,
    source: str = Query(...),
    user: CurrentUser = Depends(require_permission("console:catalog:query")),
):
    try:
        row = meta_catalog_service.get(db, source, row_id)
    except MetaCatalogError as exc:
        raise ApiError("not_found", str(exc), 404) from exc
    return ok(meta_catalog_service._row_to_json(row))


@router.post("/entries")
def create_entry(
    body: dict,
    db: DbSession,
    request: Request,
    source: str = Query(...),
    user: CurrentUser = Depends(require_permission("console:catalog:write")),
):
    payload = _payload(source, body)
    try:
        row = meta_catalog_service.create(db, source, payload)
    except MetaCatalogError as exc:
        raise ApiError("conflict", str(exc), 409) from exc
    OpsAuditRepository(db).record(
        actor=user.username,
        role=user.role,
        action="meta_catalog.create",
        profile=source,
        fields=sorted(body.keys()),
        request_id=_request_id(request),
    )
    return ok(meta_catalog_service._row_to_json(row))


@router.put("/entries/{row_id}")
def update_entry(
    row_id: int,
    body: dict,
    db: DbSession,
    request: Request,
    source: str = Query(...),
    user: CurrentUser = Depends(require_permission("console:catalog:write")),
):
    payload = _payload(source, body)
    try:
        row = meta_catalog_service.update(db, source, row_id, payload)
    except MetaCatalogError as exc:
        status = 404 if "不存在" in str(exc) else 409
        raise ApiError("not_found" if status == 404 else "conflict", str(exc), status) from exc
    OpsAuditRepository(db).record(
        actor=user.username,
        role=user.role,
        action="meta_catalog.update",
        profile=source,
        fields=sorted(body.keys()),
        request_id=_request_id(request),
    )
    return ok(meta_catalog_service._row_to_json(row))


@router.delete("/entries/{row_id}")
def delete_entry(
    row_id: int,
    db: DbSession,
    request: Request,
    source: str = Query(...),
    user: CurrentUser = Depends(require_permission("console:catalog:write")),
):
    try:
        meta_catalog_service.soft_delete(db, source, row_id)
    except MetaCatalogError as exc:
        raise ApiError("not_found", str(exc), 404) from exc
    OpsAuditRepository(db).record(
        actor=user.username,
        role=user.role,
        action="meta_catalog.delete",
        profile=source,
        fields=["id"],
        request_id=_request_id(request),
    )
    return ok({"id": row_id, "is_deleted": True})


@router.post("/entries/{row_id}/restore")
def restore_entry(
    row_id: int,
    db: DbSession,
    request: Request,
    source: str = Query(...),
    user: CurrentUser = Depends(require_permission("console:catalog:write")),
):
    try:
        row = meta_catalog_service.restore(db, source, row_id)
    except MetaCatalogError as exc:
        raise ApiError("invalid_request", str(exc), 400) from exc
    OpsAuditRepository(db).record(
        actor=user.username,
        role=user.role,
        action="meta_catalog.restore",
        profile=source,
        fields=["id"],
        request_id=_request_id(request),
    )
    return ok(meta_catalog_service._row_to_json(row))


@router.get("/export", response_class=PlainTextResponse)
def export_yaml(
    db: DbSession,
    source: str | None = None,
    user: CurrentUser = Depends(require_permission("console:catalog:query")),
):
    """导出为 catalog YAML；source 省略时返回完整文档（两段都含）。"""
    try:
        text = meta_catalog_service.export_yaml(db, source)
    except MetaCatalogError as exc:
        raise ApiError("invalid_parameter", str(exc), 400) from exc
    return PlainTextResponse(text, media_type="application/x-yaml")
