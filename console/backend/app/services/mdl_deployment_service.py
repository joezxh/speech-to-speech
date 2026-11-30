"""服务注册页的部署快照读模型（2026-11-30 原型对齐）。

console 不直连机器：部署行由 agent 采集写进 mdl_deployment，验证结果来自
verify_service 命令回执。这里把两者拼成一张视图，供 GET /services/deployments 用。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.bas_machine import BasMachine
from app.models.mdl_service import MdlDeployment, MdlService
from app.models.ops_machine_command import OpsMachineCommand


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


def overview(db: Session) -> dict[str, Any]:
    deployments = db.scalars(select(MdlDeployment).order_by(MdlDeployment.id)).all()
    machine_states = {
        row.machine_id: row.state
        for row in db.scalars(select(BasMachine)).all()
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
        items.append(
            {
                "machineId": row.machine_id,
                "modelId": row.model_card_id,
                "serviceId": row.service_id,
                "params": row.startup_params or {},
                "collectedAt": _iso(row.collected_at),
                "agentState": agent_state,
                "verifiedAt": _iso(row.verified_at),
            }
        )

    service_by_probe: dict[tuple[str, str], str] = {}
    for row in db.scalars(select(MdlService)).all():
        service_by_probe[(row.machine_id, _probe_key(row.kind, row.port))] = row.service_id

    latest: dict[tuple[str, str], OpsMachineCommand] = {}
    for row in db.scalars(
        select(OpsMachineCommand).where(OpsMachineCommand.kind == "verify_service")
    ).all():
        probe = str((row.payload or {}).get("service_id") or "")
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
            "ok": row.status == "succeeded",
            "at": _iso(row.finished_at or row.created_at),
            "status": row.status,
            "error": row.error,
        }

    return {
        "items": items,
        "checks": checks,
        "lastCollectAt": _iso(max(collected)) if collected else None,
    }
