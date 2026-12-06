"""模型供应商（provider）独立 CRUD 管理。"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.errors import ApiError
from app.core.permissions import require_permission
from app.deps import DbSession
from app.repositories import mdl_provider_repository as repo
from app.schemas.common import ok
from app.schemas.mdl_provider import ProviderCreate, ProviderMasked, ProviderRead, ProviderUpdate

router = APIRouter(prefix="/api/v1", tags=["providers"])


def _mask_read(row) -> dict:
    data = {
        "id": row.id,
        "providerId": row.provider_id,
        "name": row.name,
        "type": row.type,
        "apikey": repo.mask_apikey(row.apikey),
        "baseurl": row.baseurl,
        "timeoutSec": row.timeout_sec,
        "retryPolicy": row.retry_policy,
        "extraConfig": row.extra_config,
        "notes": row.notes,
        "source": row.source,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }
    return data


def _raw_read(row) -> dict:
    data = {
        "id": row.id,
        "providerId": row.provider_id,
        "name": row.name,
        "type": row.type,
        "apikey": row.apikey,
        "baseurl": row.baseurl,
        "timeoutSec": row.timeout_sec,
        "retryPolicy": row.retry_policy,
        "extraConfig": row.extra_config,
        "notes": row.notes,
        "source": row.source,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
    }
    return data


@router.get("/providers", response_model=dict)
def list_providers(
    db: DbSession,
    _user=Depends(require_permission("console:model:query")),
):
    rows = repo.list_providers(db)
    items = [_mask_read(r) for r in rows]
    return ok({"items": items, "total": len(items)})


@router.get("/providers/{provider_id}", response_model=dict)
def get_provider(
    provider_id: str,
    db: DbSession,
    _user=Depends(require_permission("console:model:query")),
):
    row = repo.get_provider(db, provider_id)
    if row is None:
        raise ApiError("not_found", f"provider '{provider_id}' not found", 404)
    return ok(_raw_read(row))


@router.post("/providers", response_model=dict)
def create_provider(
    payload: ProviderCreate,
    db: DbSession,
    _user=Depends(require_permission("console:model:write")),
):
    try:
        row = repo.create_provider(
            db,
            provider_id=payload.providerId,
            name=payload.name,
            type=payload.type,
            apikey=payload.apikey,
            baseurl=payload.baseurl,
            timeout_sec=payload.timeoutSec,
            retry_policy=payload.retryPolicy,
            extra_config=payload.extraConfig,
            notes=payload.notes,
            source="user",
        )
    except ValueError as exc:
        raise ApiError("conflict", str(exc), 409) from exc
    db.commit()
    return ok(_raw_read(row))


@router.put("/providers/{provider_id}", response_model=dict)
def update_provider(
    provider_id: str,
    payload: ProviderUpdate,
    db: DbSession,
    _user=Depends(require_permission("console:model:write")),
):
    updatable = payload.model_dump(exclude_unset=True)
    row = repo.update_provider(
        db,
        provider_id,
        name=updatable.get("name"),
        type=updatable.get("type"),
        apikey=updatable.get("apikey"),
        baseurl=updatable.get("baseurl"),
        timeout_sec=updatable.get("timeoutSec"),
        retry_policy=updatable.get("retryPolicy"),
        extra_config=updatable.get("extraConfig"),
        notes=updatable.get("notes"),
    )
    if row is None:
        raise ApiError("not_found", f"provider '{provider_id}' not found", 404)
    db.commit()
    return ok(_raw_read(row))


@router.delete("/providers/{provider_id}", response_model=dict)
def delete_provider(
    provider_id: str,
    db: DbSession,
    _user=Depends(require_permission("console:model:write")),
):
    try:
        deleted = repo.delete_provider(db, provider_id)
    except ValueError as exc:
        raise ApiError("forbidden", str(exc), 403) from exc
    if not deleted:
        raise ApiError("not_found", f"provider '{provider_id}' not found", 404)
    db.commit()
    return ok({"deleted": True, "providerId": provider_id})