"""模型能力元数据字典接口。

下拉分组读取与管理端分页 CRUD。读给所有登录用户（console:catalog:query），
写仅管理员（console:catalog:write）。非法参数 400，冲突 409，不存在 404。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.core.errors import ApiError
from app.core.permissions import require_permission
from app.core.security import CurrentUser
from app.deps import DbSession
from app.schemas.common import ok
from app.schemas.metadata_dictionary import (
    MetadataDictionaryListQuery,
    MetadataDictionaryQuery,
    MetadataDictionaryUpdate,
    MetadataDictionaryWrite,
)
from app.services import metadata_dictionary_service

router = APIRouter(prefix="/api/v1/metadata-dictionary", tags=["metadata-dictionary"])


def _write_kwargs(payload: MetadataDictionaryWrite) -> dict:
    return {
        "category": payload.category,
        "code": payload.code,
        "locale": payload.locale,
        "model_id": payload.model_id,
        "label": payload.label,
        "sort_order": payload.sort_order,
        "enabled": payload.enabled,
        "description": payload.description,
    }


@router.get("")
def get_dictionary(
    db: DbSession,
    category: str | None = Query(default=None),
    locale: str = Query(default="zh-CN"),
    model_id: str = Query(default=""),
    user: CurrentUser = Depends(require_permission("console:catalog:query")),
):
    try:
        query = MetadataDictionaryQuery(category=category, locale=locale, model_id=model_id)
    except Exception as exc:
        raise ApiError("invalid_parameter", str(exc), 400) from exc
    try:
        data = metadata_dictionary_service.list_groups(
            db, category=query.category, locale=query.locale, model_id=query.model_id
        )
    except metadata_dictionary_service.MetadataDictionaryError as exc:
        raise ApiError("invalid_parameter", str(exc), 400) from exc
    return ok(data)


@router.get("/entries")
def list_entries(
    db: DbSession,
    category: str | None = Query(default=None),
    locale: str | None = Query(default=None),
    model_id: str | None = Query(default=None),
    q: str | None = Query(default=None),
    include_deleted: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    user: CurrentUser = Depends(require_permission("console:catalog:query")),
):
    try:
        query = MetadataDictionaryListQuery(
            category=category, locale=locale, model_id=model_id, q=q,
            include_deleted=include_deleted, page=page, page_size=page_size,
        )
    except Exception as exc:
        raise ApiError("invalid_parameter", str(exc), 400) from exc
    try:
        data = metadata_dictionary_service.page_rows(
            db,
            category=query.category, locale=query.locale, model_id=query.model_id, q=query.q,
            include_deleted=query.include_deleted, page=query.page, page_size=query.page_size,
        )
    except metadata_dictionary_service.MetadataDictionaryError as exc:
        raise ApiError("invalid_parameter", str(exc), 400) from exc
    return ok(data)


@router.get("/entries/{row_id}")
def get_entry(
    row_id: int,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:catalog:query")),
):
    try:
        return ok(metadata_dictionary_service.get_row(db, row_id))
    except metadata_dictionary_service.MetadataDictionaryError as exc:
        raise ApiError("not_found", str(exc), 404) from exc


@router.post("/entries")
def create_entry(
    body: MetadataDictionaryWrite,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:catalog:write")),
):
    try:
        data = metadata_dictionary_service.create_row(db, **_write_kwargs(body))
    except metadata_dictionary_service.MetadataDictionaryError as exc:
        raise ApiError("conflict", str(exc), 409) from exc
    return ok(data)


@router.put("/entries/{row_id}")
def update_entry(
    row_id: int,
    body: MetadataDictionaryUpdate,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:catalog:write")),
):
    changes = body.model_dump(exclude_unset=True, by_alias=False)
    try:
        data = metadata_dictionary_service.update_row(db, row_id, **changes)
    except metadata_dictionary_service.MetadataDictionaryError as exc:
        status = 404 if "不存在" in str(exc) else 409
        raise ApiError("not_found" if status == 404 else "conflict", str(exc), status) from exc
    return ok(data)


@router.delete("/entries/{row_id}")
def delete_entry(
    row_id: int,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:catalog:write")),
):
    try:
        metadata_dictionary_service.delete_row(db, row_id)
    except metadata_dictionary_service.MetadataDictionaryError as exc:
        raise ApiError("not_found", str(exc), 404) from exc
    return ok({"id": row_id, "isDeleted": True})
