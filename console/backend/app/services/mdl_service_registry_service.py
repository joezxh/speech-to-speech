"""服务注册条目的用户态 CRUD。

契约（0060 对齐）：

- 服务本身只保存机器实例信息与 ``service_key/source``；
- 模型关联（modelCardId）统一落到 ``mdl_deployment`` 的
  ``(machine_id, service_id)`` 行：POST/PUT 非空时 upsert，显式清空时把
  对应部署行的 ``model_card_id`` 置空；
- 普通写不允许伪造 ``source`` 与时间戳；
- agent 采集快照见 ``mdl_registry_sync_service``，与本模块的人工写分离。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.bas_machine import BasMachine
from app.models.mdl_registry import MdlCard
from app.models.mdl_service import MdlDeployment, MdlService

#: 已废弃的 reg_info 键：迁移会清洗存量，普通写也不允许重新写入。
DEPRECATED_REG_INFO_KEYS = ("probeKey", "vramGb")

#: 人工写允许的状态值（与 schema/CHECK 约束一致）。
ALLOWED_STATES = ("registered", "draining")


def _iso(value: Any) -> str | None:
    return value.isoformat() if value else None


def clean_reg_info(data: dict[str, Any] | None) -> dict[str, Any]:
    """去除废弃保护键，返回新的 dict（不修改入参）。"""

    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if k not in DEPRECATED_REG_INFO_KEYS}


def _latest_deployment_map(db: Session, service_ids: list[str]) -> dict[str, MdlDeployment]:
    """每个 service_id 取最新一条 deployment（id 单调，近似最新采集/写入）。"""

    if not service_ids:
        return {}
    rows = db.scalars(
        select(MdlDeployment)
        .where(MdlDeployment.service_id.in_(service_ids))
        .order_by(MdlDeployment.id.desc())
    ).all()
    latest: dict[str, MdlDeployment] = {}
    for dep in rows:
        latest.setdefault(dep.service_id, dep)
    return latest


def _deployment_json_fields(dep: MdlDeployment | None) -> dict[str, Any]:
    if dep is None:
        return {"modelCardId": None, "modelName": None}
    # 已知卡片时 model_name 通常就是上报的原始字符串；为空则回退显示卡片 id。
    return {
        "modelCardId": dep.model_card_id,
        "modelName": dep.model_name or dep.model_card_id,
    }


def _json(row: MdlService, dep: MdlDeployment | None = None) -> dict[str, Any]:
    fields = _deployment_json_fields(dep)
    return {
        "serviceId": row.service_id,
        "serviceKey": row.service_key or row.service_id,
        "source": row.source or "manual",
        "machineId": row.machine_id or "",
        "kind": row.kind,
        "engine": row.engine,
        "port": row.port,
        "endpoint": row.endpoint,
        "state": row.state,
        "regInfo": row.reg_info or {},
        "modelCardId": fields["modelCardId"],
        "modelName": fields["modelName"],
        "createdAt": _iso(row.created_at),
        "updatedAt": _iso(row.updated_at),
    }


def _validate_machine(db: Session, machine_id: str | None) -> None:
    if machine_id and db.scalar(
        select(BasMachine.machine_id).where(BasMachine.machine_id == machine_id)
    ) is None:
        raise ApiError("invalid_request", f"machineId {machine_id} 不存在", 400)


def _validate_card(db: Session, card_id: str | None) -> str | None:
    if not card_id:
        return None
    if db.scalar(select(MdlCard.model_id).where(MdlCard.model_id == card_id)) is None:
        raise ApiError("invalid_request", f"modelCardId {card_id} 不存在", 400)
    return card_id


def _validate_port(port: Any) -> int | None:
    if port is None:
        return None
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise ApiError("invalid_request", "port 必须是 1..65535 的整数或 null", 400)
    return port


def _validate_state(state: Any) -> str:
    if state not in ALLOWED_STATES:
        raise ApiError("invalid_request", "state 只允许 registered 或 draining", 400)
    return state


def _get_pair_deployment(
    db: Session, *, machine_id: str | None, service_id: str
) -> MdlDeployment | None:
    if machine_id:
        dep = db.scalar(
            select(MdlDeployment).where(
                MdlDeployment.machine_id == machine_id,
                MdlDeployment.service_id == service_id,
            )
        )
        if dep is not None:
            return dep
    # 机器为空或配对行不存在时，回退到该服务最新的部署行（清空场景）。
    return db.scalar(
        select(MdlDeployment)
        .where(MdlDeployment.service_id == service_id)
        .order_by(MdlDeployment.id.desc())
    )


def _upsert_model_deployment(
    db: Session,
    *,
    machine_id: str,
    service_id: str,
    card_id: str | None,
    model_name: str | None = None,
) -> MdlDeployment:
    dep = db.scalar(
        select(MdlDeployment).where(
            MdlDeployment.machine_id == machine_id,
            MdlDeployment.service_id == service_id,
        )
    )
    if dep is None:
        dep = MdlDeployment(
            machine_id=machine_id,
            service_id=service_id,
            model_card_id=card_id,
            model_name=(model_name or card_id or "")[:512],
            agent_state="unregistered",
        )
        db.add(dep)
    else:
        dep.model_card_id = card_id
        if model_name:
            dep.model_name = model_name[:512]
        elif card_id and not dep.model_name:
            dep.model_name = card_id
    return dep


def list_mdl_services(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(select(MdlService).order_by(MdlService.service_id)).all()
    dep_map = _latest_deployment_map(db, [r.service_id for r in rows])
    return [_json(row, dep_map.get(row.service_id)) for row in rows]


def get_mdl_service(db: Session, service_id: str) -> MdlService:
    row = db.scalar(select(MdlService).where(MdlService.service_id == service_id))
    if row is None:
        raise ApiError("not_found", f"service {service_id} not found", 404)
    return row


def get_mdl_service_detail(db: Session, service_id: str) -> dict[str, Any]:
    row = get_mdl_service(db, service_id)
    dep = _latest_deployment_map(db, [service_id]).get(service_id)
    return _json(row, dep)


def create_mdl_service(db: Session, payload: dict) -> dict[str, Any]:
    service_id = str(payload.get("serviceId") or "").strip()
    if not service_id:
        raise ApiError("invalid_request", "serviceId is required", 400)
    if db.scalar(select(MdlService).where(MdlService.service_id == service_id)):
        raise ApiError("conflict", f"service {service_id} already exists", 409)

    machine_id = str(payload.get("machineId") or "").strip() or None
    _validate_machine(db, machine_id)

    card_id = str(payload.get("modelCardId") or "").strip() or None
    if card_id and not machine_id:
        # 部署关系必须落在具体机器上；空 machineId + modelCardId 无法成立。
        raise ApiError(
            "invalid_request",
            "modelCardId 需要与非空 machineId 一起提交（模型关系归属 mdl_deployment）",
            400,
        )
    _validate_card(db, card_id)

    service_key = str(payload.get("serviceKey") or "").strip() or service_id
    state = _validate_state(str(payload.get("state") or "registered"))
    port = _validate_port(payload.get("port"))

    row = MdlService(
        service_id=service_id,
        service_key=service_key,
        source="manual",
        machine_id=machine_id,
        kind=str(payload.get("kind") or "pipeline"),
        engine=str(payload.get("engine") or ""),
        port=port,
        endpoint=str(payload.get("endpoint") or ""),
        state=state,
        reg_info=clean_reg_info(payload.get("regInfo")),
    )
    db.add(row)
    db.flush()

    if card_id and machine_id:
        _upsert_model_deployment(
            db,
            machine_id=machine_id,
            service_id=service_id,
            card_id=card_id,
            model_name=card_id,
        )

    db.commit()
    return get_mdl_service_detail(db, service_id)


def update_mdl_service(db: Session, service_id: str, payload: dict) -> dict[str, Any]:
    row = get_mdl_service(db, service_id)

    if "machineId" in payload:
        machine_id = str(payload.get("machineId") or "").strip() or None
        _validate_machine(db, machine_id)
        row.machine_id = machine_id
    if "kind" in payload:
        row.kind = str(payload.get("kind") or "pipeline")
    if "engine" in payload:
        row.engine = str(payload.get("engine") or "")
    if "port" in payload:
        row.port = _validate_port(payload.get("port"))
    if "endpoint" in payload:
        row.endpoint = str(payload.get("endpoint") or "")
    if "state" in payload:
        row.state = _validate_state(payload.get("state"))
    if "regInfo" in payload:
        row.reg_info = clean_reg_info(payload.get("regInfo"))
    # 注意：serviceKey/source/createdAt/updatedAt 不接受普通写注入；
    # updated_at 由 ORM onupdate 与下方显式赋值维护。

    if "modelCardId" in payload:
        card_id = str(payload.get("modelCardId") or "").strip() or None
        if card_id:
            if not row.machine_id:
                raise ApiError(
                    "invalid_request",
                    "modelCardId 需要服务先绑定非空 machineId",
                    400,
                )
            _validate_card(db, card_id)
            _upsert_model_deployment(
                db,
                machine_id=row.machine_id,
                service_id=service_id,
                card_id=card_id,
                model_name=card_id,
            )
        else:
            dep = _get_pair_deployment(
                db, machine_id=row.machine_id, service_id=service_id
            )
            if dep is not None:
                dep.model_card_id = None

    db.commit()
    return get_mdl_service_detail(db, service_id)


def delete_mdl_service(db: Session, service_id: str) -> None:
    row = get_mdl_service(db, service_id)
    # 显式删除部署行，兼容未开启 FK cascade 的 SQLite 测试库。
    for dep in db.scalars(
        select(MdlDeployment).where(MdlDeployment.service_id == service_id)
    ):
        db.delete(dep)
    db.delete(row)
    db.commit()
