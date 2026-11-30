"""服务注册 CRUD：读给操作员，写仅管理员。"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.permissions import require_permission
from app.deps import DbSession
from app.schemas.common import ok
from app.schemas.mdl_service import MdlServiceCreate, MdlServiceUpdate
from app.services import mdl_deployment_service, mdl_service_registry_service

router = APIRouter(prefix="/api/v1", tags=["services"])


@router.get("/services/deployments")
def list_service_deployments(
    db: DbSession,
    _user=Depends(require_permission("console:service:query")),
):
    return ok(mdl_deployment_service.overview(db))


@router.get("/services")
def list_mdl_services(
    db: DbSession,
    _user=Depends(require_permission("console:service:query")),
):
    return ok({"items": mdl_service_registry_service.list_mdl_services(db)})


@router.get("/services/{service_id}")
def get_mdl_service(
    service_id: str,
    db: DbSession,
    _user=Depends(require_permission("console:service:query")),
):
    return ok(mdl_service_registry_service._json(mdl_service_registry_service.get_mdl_service(db, service_id)))


@router.post("/services")
def create_mdl_service(
    payload: MdlServiceCreate,
    db: DbSession,
    _user=Depends(require_permission("console:service:write")),
):
    return ok(mdl_service_registry_service.create_mdl_service(db, payload.model_dump()))


@router.put("/services/{service_id}")
def update_mdl_service(
    service_id: str,
    payload: MdlServiceUpdate,
    db: DbSession,
    _user=Depends(require_permission("console:service:write")),
):
    return ok(mdl_service_registry_service.update_mdl_service(db, service_id, payload.model_dump(exclude_unset=True)))


@router.delete("/services/{service_id}")
def delete_mdl_service(
    service_id: str,
    db: DbSession,
    _user=Depends(require_permission("console:service:write")),
):
    mdl_service_registry_service.delete_mdl_service(db, service_id)
    return ok({"service_id": service_id, "deleted": True})
