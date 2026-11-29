"""服务注册 CRUD：读给操作员，写仅管理员。"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.permissions import require_permission
from app.deps import DbSession
from app.schemas.common import ok
from app.schemas.service import ServiceCreate, ServiceUpdate
from app.services import service_registry_service

router = APIRouter(prefix="/api/v1", tags=["services"])


@router.get("/services")
def list_services(
    db: DbSession,
    _user=Depends(require_permission("console:service:query")),
):
    return ok({"items": service_registry_service.list_services(db)})


@router.get("/services/{service_id}")
def get_service(
    service_id: str,
    db: DbSession,
    _user=Depends(require_permission("console:service:query")),
):
    return ok(service_registry_service._json(service_registry_service.get_service(db, service_id)))


@router.post("/services")
def create_service(
    payload: ServiceCreate,
    db: DbSession,
    _user=Depends(require_permission("console:service:write")),
):
    return ok(service_registry_service.create_service(db, payload.model_dump()))


@router.put("/services/{service_id}")
def update_service(
    service_id: str,
    payload: ServiceUpdate,
    db: DbSession,
    _user=Depends(require_permission("console:service:write")),
):
    return ok(service_registry_service.update_service(db, service_id, payload.model_dump(exclude_unset=True)))


@router.delete("/services/{service_id}")
def delete_service(
    service_id: str,
    db: DbSession,
    _user=Depends(require_permission("console:service:write")),
):
    service_registry_service.delete_service(db, service_id)
    return ok({"service_id": service_id, "deleted": True})
