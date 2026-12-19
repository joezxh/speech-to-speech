"""机器 ↔ 管线关联聚合（设计 2026-12-01 §5.4）。

每台机器一行投影：生效 profile（回落链）→ 管线行（profile 对应行）→
运行态快照摘要 → 最近命令。

发布/版本台账已移除（cfg_version 表已下线），因此"发布状态"没有真源：
本模块只给 revision（文档修订号）与 compare（快照是否覆盖最后一次成功下发），
并显式带 publishedUnsupported，避免留一个看起来有值其实恒为 None 的假字段。
状态推导统一走 machine_relation_status（前后端同一套口径）。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.bas_machine import BasMachine, OpsWorkload
from app.models.pipe_engine_snapshot import OpsEngineSnapshot
from app.models.pipe_pipeline import CfgPipelineInstance
from app.services import cfg_machine_config_service
from app.services.agent_config_service import resolve_machine_profile
from app.services.machine_relation_service import acked_deploy_at
from app.services.machine_relation_status import pipeline_compare, snapshot_state

# 快照新鲜度阈值（秒）：对齐 agent 心跳节拍（60s）×3。
SNAPSHOT_STALE_S = 180
_LAST_COMMAND_LIMIT = 1


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def build_overview(db: Session, machine: BasMachine) -> dict[str, Any]:
    from app.services import machine_command_service  # noqa: PLC0415

    profile = resolve_machine_profile(db, machine)
    snapshot = db.scalar(
        select(OpsEngineSnapshot).where(OpsEngineSnapshot.machine_id == machine.machine_id)
    )
    pipeline_row = db.scalar(
        select(CfgPipelineInstance).where(
            CfgPipelineInstance.profile == profile,
            CfgPipelineInstance.is_template.is_(False),
        )
    )
    template_name = None
    if pipeline_row is not None and pipeline_row.template_id:
        template = db.scalar(
            select(CfgPipelineInstance).where(CfgPipelineInstance.id == pipeline_row.template_id)
        )
        template_name = template.name if template else None

    now = datetime.now(timezone.utc)
    snap_state = snapshot_state(snapshot, now)
    graph = (snapshot.graph if snapshot else None) or {}
    spec_hash = str(graph.get("spec_hash") or "")
    compare = pipeline_compare(
        snap_state=snap_state,
        spec_hash=spec_hash,
        deployed_at=acked_deploy_at(db, machine.machine_id),
        reported_at=snapshot.reported_at if snapshot else None,
    )
    # 快照比对按「最后一次被 agent 确认（ack）的下发时间」判定，spec_hash
    # 仅作为展示字段（口径与管线原型一致）。四态对前端契约直接可见。
    snapshot_compare = compare
    backends = sorted(
        {
            n.get("backend")
            for n in graph.get("nodes", [])
            if isinstance(n, dict) and n.get("backend")
        }
    )

    # 模型摘要只取机器端实际生效的 workload 声明。引擎 capabilities 没有
    # models 字段（/v1/realtime/capabilities 只回 pipelines[]），不得用它伪装非空。
    models_summary = sorted(
        {
            row.model
            for row in db.scalars(
                select(OpsWorkload).where(OpsWorkload.machine_id == machine.machine_id)
            ).all()
            if row.model
        }
    ) or None
    # 参数摘要：真实漂移计数（目录不可用时显式 None，不伪造 0）
    try:
        params_summary: dict[str, Any] | None = cfg_machine_config_service.drift(
            db, machine.machine_id
        )
    except ApiError:
        params_summary = None

    commands = machine_command_service.list_for_machine(
        db, machine.machine_id, limit=_LAST_COMMAND_LIMIT
    )
    last_command = None
    if commands:
        cmd = commands[0]
        last_command = {
            "commandId": cmd.get("command_id"),
            "kind": cmd.get("kind"),
            "status": cmd.get("status"),
            "error": cmd.get("error"),
            "createdAt": cmd.get("created_at").isoformat() if cmd.get("created_at") else None,
        }

    return {
        "machineId": machine.machine_id,
        "name": machine.addr,
        "role": machine.role,
        "state": machine.state,
        "profile": profile,
        "pipeline": {
            "name": pipeline_row.name if pipeline_row else profile,
            "pipelineId": pipeline_row.id if pipeline_row else None,
            # 发布台账已下线（cfg_version 表已删），没有"发布版本"真源：
            # 只给文档修订号，并显式声明该维度不可用，避免留恒 None 的假字段。
            "version": None,
            "revision": pipeline_row.revision if pipeline_row else None,
            "status": None,
            "publishedUnsupported": True,
            "schemaVersion": graph.get("schema_version"),
            "publishedAt": None,
            "templateId": pipeline_row.template_id if pipeline_row else None,
            "templateName": template_name,
            "source": "direct" if pipeline_row else None,
        },
        "snapshotCompare": snapshot_compare,
        "pipelineCompare": compare,
        "snapshotState": snap_state,
        "specHash": spec_hash or None,
        "modelsSummary": models_summary,
        "servicesSummary": backends or None,
        "paramsSummary": params_summary,
        "lastReportAt": _iso(snapshot.reported_at) if snapshot else None,
        "lastCommand": last_command,
    }


def list_overviews(db: Session) -> list[dict[str, Any]]:
    machines = db.scalars(select(BasMachine).order_by(BasMachine.machine_id)).all()
    return [build_overview(db, m) for m in machines]
