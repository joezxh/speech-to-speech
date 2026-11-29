"""服务注册条目的用户态 CRUD（快照数据仍由 agent 采集覆盖）。"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.db.base import utcnow
from app.models.service_registry import ParamServiceRegistry


def _json(row: ParamServiceRegistry) -> dict[str, Any]:
    return {
        "serviceId": row.service_id, "machineId": row.machine_id, "kind": row.kind,
        "engine": row.engine, "port": row.port, "endpoint": row.endpoint,
        "state": row.state, "regInfo": row.reg_info, "modelCardId": row.model_card_id,
    }


def list_services(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(select(ParamServiceRegistry).order_by(ParamServiceRegistry.service_id)).all()
    return [_json(row) for row in rows]


def get_service(db: Session, service_id: str) -> ParamServiceRegistry:
    row = db.scalar(select(ParamServiceRegistry).where(ParamServiceRegistry.service_id == service_id))
    if row is None:
        raise ApiError("not_found", f"service {service_id} not found", 404)
    return row


def create_service(db: Session, payload: dict) -> dict[str, Any]:
    service_id = str(payload.get("serviceId") or "")
    if not service_id:
        raise ApiError("invalid_request", "serviceId is required", 400)
    if db.scalar(select(ParamServiceRegistry).where(ParamServiceRegistry.service_id == service_id)):
        raise ApiError("conflict", f"service {service_id} already exists", 409)
    row = ParamServiceRegistry(
        service_id=service_id,
        machine_id=str(payload.get("machineId") or ""),
        kind=str(payload.get("kind") or "pipeline"),
        engine=str(payload.get("engine") or ""),
        port=payload.get("port"),
        endpoint=str(payload.get("endpoint") or ""),
        state=str(payload.get("state") or "registered"),
        reg_info=dict(payload.get("regInfo") or {}),
        model_card_id=payload.get("modelCardId"),
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(row)
    db.commit()
    return _json(row)


def update_service(db: Session, service_id: str, payload: dict) -> dict[str, Any]:
    row = get_service(db, service_id)
    mapping = {
        "machineId": "machine_id", "kind": "kind", "engine": "engine", "port": "port",
        "endpoint": "endpoint", "state": "state", "regInfo": "reg_info",
        "modelCardId": "model_card_id",
    }
    for raw, attr in mapping.items():
        if raw in payload:
            setattr(row, attr, payload[raw])
    row.updated_at = utcnow()
    db.commit()
    return _json(row)


def delete_service(db: Session, service_id: str) -> None:
    row = get_service(db, service_id)
    db.delete(row)
    db.commit()
