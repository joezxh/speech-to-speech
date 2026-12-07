"""console ↔ agent 引擎内省同步：快照上报、摘要比对、按需拉取与校验。

console 绝不直连 pipeline。所有拉取都落 machine_command 队列，等待 agent
回执；超时/离线只降级，不伪造目录或校验结果。
"""

from __future__ import annotations

import asyncio
from typing import Any

from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.db.base import utcnow
from app.models.bas_instance import BasInstance
from app.models.pipe_engine_snapshot import PipeEngineSnapshot
from app.repositories.ops_audit_repository import OpsAuditRepository
from app.services import command_waiter, machine_command_service

_KINDS = {"catalog", "graph", "engine_info"}


def _machine_id_for_instance(db: Session, instance_id: str) -> str | None:
    row = db.execute(
        select(BasInstance.machine_id).where(BasInstance.instance_id == instance_id)
    ).first()
    return row[0] if row and row[0] else None


def handle_report(
    db: Session, machine_id: str, kind: str, digest: str, payload: dict
) -> dict[str, Any]:
    """按 kind 幂等 upsert 快照；同一机器永远只有一行。"""
    if kind not in _KINDS:
        raise ApiError("invalid_request", f"unknown kind: {kind}", 400)
    row = db.scalar(
        select(PipeEngineSnapshot).where(
            PipeEngineSnapshot.machine_id == machine_id
        )
    )
    if row is None:
        row = PipeEngineSnapshot(machine_id=machine_id)
        db.add(row)
    setattr(row, kind, dict(payload or {}))
    if digest:
        row.digest = digest
        row.payload_digest = digest
    generated_at = (payload or {}).get("generatedAt")
    version = (payload or {}).get("pipelineVersion")
    # agent 上报 pipelineVersion / generatedAt 可能为空串（引擎不常上报版本号，
    # 生成时间也没实现），用 fallback 让前端总能看到值：
    #   - generated_at 空串时用当前 utcnow() — "快照何时被 agent 上报"
    #   - pipeline_version 真没地方挖，留空让前端显示 —（诚实标注 agent 未上报）
    now = utcnow()
    row.generated_at = str(generated_at).strip()[:40] if generated_at else now.isoformat()
    if version:
        row.pipeline_version = str(version).strip()[:64]
    # 上报时间必须跟着每次上报刷新：快照新鲜度（180s 阈值）据此判断，
    # 停在首次上报会让还在正常上报的机器被判成 offline。
    row.reported_at = now
    row.updated_at = now
    row.state = "ok"
    OpsAuditRepository(db).record(
        actor=machine_id,
        role="",
        action="pipeline.snapshot.report",
        profile=machine_id,
        fields=["kind", "digest"],
    )
    return {"machine_id": machine_id, "kind": kind, "digest": row.digest}


def digest_matches(db: Session, instance_id: str, reported_digest: str) -> bool:
    """心跳摘要与快照一致才算命中；空摘要、未注册、未上报一律 false。"""
    machine_id = _machine_id_for_instance(db, instance_id)
    if not machine_id or not reported_digest:
        return False
    row = db.scalar(
        select(PipeEngineSnapshot.digest).where(
            PipeEngineSnapshot.machine_id == machine_id
        )
    )
    return bool(row and row == reported_digest)


def on_heartbeat(db: Session, machine_id: str, reported_digest: str) -> None:
    """心跳驱动的快照维护：

    - digest 稳定 → 轻量 touch reported_at（agent 在确认快照仍然有效），不触发全量采集
    - digest 漂移或为空 → 下发 pipeline_inspect 走全量采集
    """
    row = db.scalar(
        select(PipeEngineSnapshot).where(
            PipeEngineSnapshot.machine_id == machine_id
        )
    )
    if row and reported_digest and row.digest == reported_digest:
        row.reported_at = utcnow()
        db.commit()
        return
    active = machine_command_service.list_for_machine(db, machine_id, limit=20)
    if any(item["kind"] == "pipeline_inspect" and item["status"] == "pending" for item in active):
        return
    try:
        machine_command_service.issue(
            db, machine_id, "pipeline_inspect", actor="system-heartbeat"
        )
    except (KeyError, ValueError) as exc:
        logger.warning("pipeline inspect command skipped on {}: {}", machine_id, exc)


def _wait(command_id: str, timeout_s: float) -> dict | None:
    return asyncio.run(command_waiter.command_waiter.wait(command_id, timeout_s))


def request_inspect(
    db: Session,
    instance_id: str,
    kinds: list[str] | None = None,
    timeout_s: float = 10.0,
) -> dict[str, Any]:
    """经 machine_command 拉取本机引擎快照；未注册/超时一律降级。"""
    machine_id = _machine_id_for_instance(db, instance_id)
    if not machine_id:
        return {"ok": False, "degraded": True, "reason": "instance_not_registered"}
    try:
        command = machine_command_service.issue(
            db,
            machine_id,
            "pipeline_inspect",
            actor="system-inspect",
            payload={"kinds": list(kinds or [])},
            ttl_s=max(10, int(timeout_s) + 2),
        )
    except (KeyError, ValueError) as exc:
        return {"ok": False, "degraded": True, "reason": str(exc)}
    report = _wait(command["command_id"], timeout_s)
    if report is None:
        return {"ok": False, "degraded": True, "reason": "agent_timeout"}
    if not report.get("ok"):
        return {"ok": False, "degraded": True, "reason": report.get("error") or "agent_error"}
    return {"ok": True, "degraded": False, "result": dict(report.get("result") or {})}


def run_engine_validate(
    db: Session,
    instance_id: str,
    yaml_text: str,
    environ: dict[str, str] | None = None,
    timeout_s: float = 10.0,
) -> dict | None:
    """经 agent 在目标机器执行引擎校验；超时返回 None，绝不本地猜测结果。"""
    machine_id = _machine_id_for_instance(db, instance_id)
    if not machine_id:
        return None
    try:
        command = machine_command_service.issue(
            db,
            machine_id,
            "pipeline_validate",
            actor="system-inspect",
            payload={"yaml_text": yaml_text, "environ": dict(environ or {})},
        )
    except (KeyError, ValueError):
        return None
    report = _wait(command["command_id"], timeout_s)
    if report is None or not report.get("ok"):
        return None
    return dict(report.get("result") or {})