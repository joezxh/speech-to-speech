"""服务注册页的部署快照读模型（2026-11-30 原型对齐，0060 契约扩展）。

console 不直连机器：部署行由 agent 采集写进 mdl_deployment，验证结果来自
health_check / verify_service 命令回执。这里把服务实例、部署快照与检查结果
拼成一张视图，供 GET /services/deployments 用。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.bas_machine import BasMachine
from app.models.mdl_service import MdlDeployment, MdlService
from app.models.ops_machine_command import OpsMachineCommand

#: 参与服务健康聚合的命令类型。
CHECK_KINDS = ("health_check", "verify_service")


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _machine_state(state: str) -> str:
    return {
        "ok": "online",
        "warn": "degraded",
        "draining": "draining",
    }.get(state, "offline")


def _probe_key(kind: str, port: int | None) -> str:
    return f"{kind}:{port}" if port is not None else kind


def _check_succeeded(row: OpsMachineCommand) -> bool:
    """命令成功且回执没有显式 ok=False。

    老版本 agent 的成功回执可能没有 result.ok（仅 status=succeeded），
    此时按成功处理；只有显式 ``result.ok is False`` 才判失败。
    """

    if row.status != "succeeded":
        return False
    result = row.result if isinstance(row.result, dict) else {}
    return result.get("ok") is not False


def overview(db: Session) -> dict[str, Any]:
    deployments = db.scalars(select(MdlDeployment).order_by(MdlDeployment.id)).all()
    machine_states = {
        row.machine_id: row.state
        for row in db.scalars(select(BasMachine)).all()
    }
    # 批量读取服务实例，避免逐行 N+1 查询；service_id 全局唯一。
    services = {
        row.service_id: row for row in db.scalars(select(MdlService)).all()
    }

    items: list[dict[str, Any]] = []
    collected: list[datetime] = []
    for row in deployments:
        state = machine_states.get(row.machine_id)
        if state is not None:
            agent_state = _machine_state(state)
        else:
            agent_state = row.agent_state or "unregistered"
        if row.collected_at is not None:
            collected.append(row.collected_at)
        service = services.get(row.service_id)
        items.append(
            {
                "machineId": row.machine_id,
                # 兼容旧前端：modelId 仍是已知卡片 FK（未知模型时为 None）。
                "modelId": row.model_card_id,
                "modelName": row.model_name or row.model_card_id,
                "serviceId": row.service_id,
                "serviceKey": (service.service_key if service else "") or row.service_id,
                "source": (service.source if service else None) or "agent",
                "kind": service.kind if service else "",
                "endpoint": service.endpoint if service else "",
                "port": service.port if service else None,
                "createdAt": _iso(service.created_at if service else row.created_at),
                "updatedAt": _iso(service.updated_at if service else row.updated_at),
                "params": row.startup_params or {},
                "collectedAt": _iso(row.collected_at),
                "agentState": agent_state,
                "verifiedAt": _iso(row.verified_at),
            }
        )

    service_by_probe: dict[tuple[str | None, str], str] = {}
    for row in services.values():
        service_by_probe[(row.machine_id, _probe_key(row.kind, row.port))] = row.service_id

    latest: dict[tuple[str, str], OpsMachineCommand] = {}
    for row in db.scalars(
        select(OpsMachineCommand).where(OpsMachineCommand.kind.in_(CHECK_KINDS))
    ).all():
        probe = str((row.payload or {}).get("service_id") or "")
        if not probe:
            continue
        key = (row.machine_id, probe)
        old = latest.get(key)
        if old is None or (row.created_at, row.id) > (old.created_at, old.id):
            latest[key] = row

    checks: dict[str, dict[str, Any]] = {}
    for (machine_id, probe), row in latest.items():
        service_id = service_by_probe.get((machine_id, probe))
        if not service_id and ":" in probe:
            service_id = service_by_probe.get((machine_id, probe.split(":", 1)[0]))
        if not service_id:
            continue
        checks[f"service:{service_id}:{machine_id}"] = {
            "ok": _check_succeeded(row),
            "at": _iso(row.finished_at or row.created_at),
            "status": row.status,
            "error": row.error,
        }

    return {
        "items": items,
        "checks": checks,
        "lastCollectAt": _iso(max(collected)) if collected else None,
    }
