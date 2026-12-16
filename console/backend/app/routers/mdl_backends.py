"""模型后端（mdl_backend）独立 CRUD 管理，编辑权按 source 划分（设计 D1）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.errors import ApiError
from app.core.permissions import require_permission
from app.deps import DbSession
from app.repositories import mdl_registry_repository as repo
from app.schemas.common import ok
from app.schemas.mdl_backend import MdlBackendCreate, MdlBackendUpdate

router = APIRouter(prefix="/api/v1", tags=["backends"])


@router.get("/backends", response_model=dict)
def list_backends(
    db: DbSession,
    kind: str = "",
    _user=Depends(require_permission("console:model:query")),
):
    rows = repo.list_backends(db, kind=kind)
    items = [repo.backend_json(row) for row in rows]
    return ok({"items": items, "total": len(items)})


@router.get("/backends/{backend_name}", response_model=dict)
def get_backend(
    backend_name: str,
    db: DbSession,
    _user=Depends(require_permission("console:model:query")),
):
    row = repo.get_mdl_backend(db, backend_name)
    if row is None:
        raise ApiError("not_found", f"backend '{backend_name}' not found", 404)
    return ok(repo.backend_json(row))


@router.post("/backends", response_model=dict)
def create_backend(
    payload: MdlBackendCreate,
    db: DbSession,
    _user=Depends(require_permission("console:model:write")),
):
    try:
        row = repo.create_backend(db, payload.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise ApiError("conflict", str(exc), 409) from exc
    db.commit()
    return ok(repo.backend_json(row))


@router.put("/backends/{backend_name}", response_model=dict)
def update_backend(
    backend_name: str,
    payload: MdlBackendUpdate,
    db: DbSession,
    _user=Depends(require_permission("console:model:write")),
):
    changes = payload.model_dump(exclude_unset=True)
    try:
        row = repo.update_backend(db, backend_name, changes)
    except ValueError as exc:
        if str(exc) == "readonly_fields":
            raise ApiError("forbidden", "sync-owned fields are read-only for this backend", 403) from exc
        raise ApiError("conflict", str(exc), 409) from exc
    if row is None:
        raise ApiError("not_found", f"backend '{backend_name}' not found", 404)
    db.commit()
    return ok(repo.backend_json(row))


@router.delete("/backends/{backend_name}", response_model=dict)
def delete_backend(
    backend_name: str,
    db: DbSession,
    _user=Depends(require_permission("console:model:write")),
):
    try:
        deleted = repo.delete_backend(db, backend_name)
    except ValueError as exc:
        if str(exc) == "in_use":
            raise ApiError("forbidden", "backend is referenced by model cards", 403) from exc
        raise ApiError("conflict", str(exc), 409) from exc
    if not deleted:
        raise ApiError("not_found", f"backend '{backend_name}' not found", 404)
    db.commit()
    return ok({"deleted": True, "backendKey": backend_name})
