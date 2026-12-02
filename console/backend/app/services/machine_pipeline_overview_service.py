"""机器 ↔ 管线关联聚合（设计 2026-12-01 §5.4）。

每台机器一行投影：生效 profile（回落链）→ 当前发布版本（含来源模板）→
运行态对比（spec_hash 同形比较）→ 摘要与最近命令。

**对比键是 spec_hash，不是 snapshot.digest**：agent 上报的 digest 是
``{engine_version, spec_hash, catalog_digest}`` 规范化 JSON 的 16 位截断
sha256（混入引擎版本与目录），与 cfg_version.yaml_sha256（渲染 YAML 文本
全长 sha256）输入与长度都不同、永不相等。正确做法：发布时存
``cfg_version.spec_hash``（与引擎 introspection.spec_hash 同算法），与
快照 ``graph.spec_hash``（64 位、对解析后 document 同形态计算）同形比较。

状态口径（不得伪装正常）：
- ``match``：两侧 spec_hash 均为 64 位 hex 且相等；
- ``drift``：两侧均为 64 位 hex 但不等；
- ``offline``：快照行缺失，或上报时间超过 SNAPSHOT_STALE_S；
- ``unknown``：快照存在但 graph 无 64 位 spec_hash（或机器无发布版本）。
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.bas_machine import BasMachine
from app.models.cfg_version import CfgVersion
from app.models.pipe_engine_snapshot import PipeEngineSnapshot
from app.models.pipe_pipeline import PipePipeline
from app.services.agent_config_service import resolve_machine_profile

_HEX64 = re.compile(r"^[0-9a-f]{64}$")
# 快照新鲜度阈值（秒）：对齐 agent 心跳节拍（60s）×3；设计 §7 留给实现者的常量。
SNAPSHOT_STALE_S = 180
# 最近一次下发命令展示条数。
_LAST_COMMAND_LIMIT = 1


def _hex64(value: Any) -> bool:
    return isinstance(value, str) and bool(_HEX64.match(value))


def _freshness(snapshot: PipeEngineSnapshot | None, now: datetime) -> str:
    """offline = 快照缺失或上报超阈；unknown = 有快照但 graph 无可用 spec_hash。"""
    if snapshot is None:
        return "offline"
    reported_at = snapshot.reported_at
    if reported_at is not None:
        aware = reported_at if reported_at.tzinfo else reported_at.replace(tzinfo=timezone.utc)
        if (now - aware).total_seconds() > SNAPSHOT_STALE_S:
            return "offline"
    if not _hex64((snapshot.graph or {}).get("spec_hash")):
        return "unknown"
    return "pending"


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def build_overview(db: Session, machine: BasMachine) -> dict[str, Any]:
    from app.services import machine_command_service  # noqa: PLC0415

    profile = resolve_machine_profile(db, machine)
    snapshot = db.scalar(
        select(PipeEngineSnapshot).where(PipeEngineSnapshot.machine_id == machine.machine_id)
    )
    # 复审 P2：只取 live 版本作为"当前发布"——publishing/rolled_back/失败行
    # 参与 match/drift 对比会把语义带偏。
    published = db.scalar(
        select(CfgVersion)
        .where(CfgVersion.profile == profile, CfgVersion.status == "live")
        .order_by(CfgVersion.version.desc())
    )

    source_row = (
        db.get(PipePipeline, published.source_pipeline_id)
        if published is not None and published.source_pipeline_id
        else None
    )
    template_name = None
    if published is not None and published.source_template_id:
        tpl = db.get(PipePipeline, published.source_template_id)
        template_name = tpl.name if tpl else None

    compare = _freshness(snapshot, datetime.now(timezone.utc))
    if compare == "pending":
        published_hash = published.spec_hash if published else None
        reported = (snapshot.graph or {}).get("spec_hash")
        if _hex64(published_hash):
            compare = "match" if reported == published_hash else "drift"
        else:
            compare = "unknown"

    graph = (snapshot.graph if snapshot else None) or {}
    engine_info = (snapshot.engine_info if snapshot else None) or {}
    backends = sorted(
        {
            n.get("backend")
            for n in graph.get("nodes", [])
            if isinstance(n, dict) and n.get("backend")
        }
    )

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
            "name": source_row.name if source_row else profile,
            "pipelineId": published.source_pipeline_id if published else None,
            "version": published.version if published else None,
            "status": published.status if published else None,
            "schemaVersion": graph.get("schema_version"),
            "publishedAt": _iso(published.created_at) if published else None,
            "templateId": published.source_template_id if published else None,
            "templateName": template_name,
            "source": ("template" if template_name else "direct") if published else None,
        },
        "snapshotCompare": compare,
        "modelsSummary": (engine_info.get("capabilities") or {}).get("models") or None,
        "servicesSummary": backends or None,
        "paramsSummary": None,
        "lastReportAt": _iso(snapshot.reported_at) if snapshot else None,
        "lastCommand": last_command,
    }


def list_overviews(db: Session) -> list[dict[str, Any]]:
    machines = db.scalars(select(BasMachine).order_by(BasMachine.machine_id)).all()
    return [build_overview(db, m) for m in machines]
