"""机器关联聚合服务：console 机器页关联视图与配置闭环的数据源。

关联口径（全站唯一真源，别处不要另写一套）：

- 机器      ``bas_machine``（父实体）
- 实例      ``bas_instance.machine_id`` —— 只作展示与下发/热更目标，
            **不参与管线回落**（实例没有 profile 列）
- 生效 profile  ``agent_config_service.resolve_machine_profile``
            （机器 profile → 集群基线 → prod）
- 管线      ``pipe_pipeline`` 非模板行（profile 唯一），即机器实际关联的线上管线
- 引擎快照  ``pipe_engine_snapshot``（一机一行，最近一次上报）
- 模型/服务  ``mdl_service`` + ``mdl_deployment`` + ``mdl_card``，
            机器端实际生效的模型与参数来自 ``ops_workload``（agent 采集，只读）
- 参数期望  profile live → catalog 默认（``cfg_machine_config_service``）；
            实测值来自 agent 上报的 ``cfg_machine_value``
- 集群      ``bas_machine.cluster_id`` → ``bas_cluster.name``（含基线 profile）

列表级只回摘要（计数与标识），快照三段 JSON 只在详情级返回——机器页 5s
轮询，放全文会把流量放大一个数量级。所有查询批量执行，禁止 N+1。
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.exposure import mask_value
from app.models.bas_cluster import BasCluster
from app.models.bas_instance import BasInstance
from app.models.bas_machine import BasMachine, OpsWorkload
from app.models.cfg_machine_config import (
    CfgAgentConfigVersion,
    CfgMachineDraft,
    CfgMachineValue,
)
from app.models.mdl_registry import MdlCard
from app.models.mdl_service import MdlDeployment, MdlService
from app.models.pipe_engine_snapshot import OpsEngineSnapshot
from app.models.pipe_pipeline import CfgPipelineInstance
from app.services import (
    agent_config_service,
    cfg_machine_config_service,
    publish_flow_service,
)
from app.services.cfg_param_scope import resolve_scope
from app.services.machine_relation_status import (
    config_state,
    pipeline_compare,
    relation_badges,
    snapshot_state,
)

_MODEL_SPLIT = re.compile(r"(?:[,\s]*·[,\s]*|[,\s]+)")


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _split_models(raw: str | None) -> list[str]:
    """workload.model 可能是逗号/空格分隔的多个模型 id。"""
    if not raw:
        return []
    return [item for item in _MODEL_SPLIT.split(raw) if item]


def _group(rows: list[Any], key: str) -> dict[str, list[Any]]:
    out: dict[str, list[Any]] = {}
    for row in rows:
        out.setdefault(str(getattr(row, key) or ""), []).append(row)
    return out


class _ExpectedCache:
    """按 profile 缓存期望值表（一次读基底文档定位全部目录键）。"""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._cache: dict[str, dict[str, tuple[str | None, str]] | None] = {}

    def get(self, profile: str) -> dict[str, tuple[str | None, str]] | None:
        if profile not in self._cache:
            try:
                self._cache[profile] = cfg_machine_config_service.expected_map(self._db, profile)
            except ApiError:
                # 目录不可用 → 期望值不可知，返回 None 让上层显式标 unknown。
                self._cache[profile] = None
        return self._cache[profile]


# ── 摘要构造 ────────────────────────────────────────────────────────────────


def _catalog_summary(catalog: dict | None) -> dict:
    catalog = catalog if isinstance(catalog, dict) else {}
    nodes = [n for n in (catalog.get("node_types") or []) if isinstance(n, dict)]
    backends = [b for b in (catalog.get("backends") or []) if isinstance(b, dict)]
    return {
        "engineVersion": str(catalog.get("engine_version") or ""),
        "nodeTypeCount": len(nodes),
        "nodeTypes": [str(n.get("type") or "") for n in nodes],
        "backendCount": len(backends),
        "backends": [str(b.get("name") or "") for b in backends],
        "constraints": catalog.get("constraints") or [],
    }


def _graph_summary(graph: dict | None) -> dict:
    graph = graph if isinstance(graph, dict) else {}
    nodes = [n for n in (graph.get("nodes") or []) if isinstance(n, dict)]
    edges = [e for e in (graph.get("edges") or []) if isinstance(e, dict)]
    return {
        "specHash": str(graph.get("spec_hash") or ""),
        "bootId": str(graph.get("boot_id") or ""),
        "schemaVersion": graph.get("schema_version"),
        "nodeCount": len(nodes),
        "edgeCount": len(edges),
        "nodes": [
            {
                "id": str(n.get("id") or ""),
                "type": str(n.get("type") or ""),
                "backend": str(n.get("backend") or ""),
                "enabled": bool(n.get("enabled", True)),
                "state": n.get("state"),
            }
            for n in nodes
        ],
        "edges": edges,
    }


def _engine_info_summary(engine_info: dict | None) -> dict:
    engine_info = engine_info if isinstance(engine_info, dict) else {}
    caps = engine_info.get("capabilities")
    caps = caps if isinstance(caps, dict) else {}
    pipelines = caps.get("pipelines")
    pool = engine_info.get("pool")
    pool_units: list[Any] = []
    if isinstance(pool, list):
        pool_units = pool
    elif isinstance(pool, dict):
        raw = pool.get("units")
        pool_units = raw if isinstance(raw, list) else []
    return {
        "pipelines": pipelines if isinstance(pipelines, list) else [],
        "poolSize": len(pool_units) if pool_units else None,
        "pool": pool,
    }


def _apply_mode(entry: Any) -> str:
    """生效方式：hot=热更新生效；start/container=重启生效；空=未知（不伪装）。"""
    effect = str(getattr(entry, "effect", "") or "").lower()
    if effect == "hot":
        return "hot"
    if effect in ("start", "container"):
        return "restart"
    return "unknown"


def _model_rows(
    workloads: list[OpsWorkload],
    deployments: list[MdlDeployment],
    cards: dict[str, MdlCard],
    cards_lc: dict[str, str] | None = None,
) -> list[dict]:
    model_ids: list[str] = []
    for workload in workloads:
        for mid in _split_models(workload.model):
            if mid not in model_ids:
                model_ids.append(mid)
    for dep in deployments:
        if dep.model_card_id and dep.model_card_id not in model_ids:
            model_ids.append(dep.model_card_id)
    rows: list[dict] = []
    for mid in model_ids:
        card = cards.get(mid)
        if card is None and cards_lc:
            resolved = cards_lc.get(mid.lower())
            if resolved and resolved != mid:
                card = cards.get(resolved)
        related = [d for d in deployments if d.model_card_id == mid]
        rows.append(
            {
                "modelId": mid,
                "name": card.name if card else "",
                "kind": card.kind if card else "",
                "version": card.version if card else "",
                "backendName": card.backend_name if card else "",
                "minVramGb": card.min_vram_gb if card else None,
                "status": card.status if card else "",
                "deployment": card.deployment if card else "",
                "inRegistry": card is not None,
                "services": sorted({d.service_id for d in related}),
                "startupParams": dict(related[0].startup_params or {}) if related else {},
                "agentState": related[0].agent_state if related else "",
                "verifiedAt": _iso(related[0].verified_at) if related else None,
            }
        )
    return rows


def _service_rows(
    services: list[MdlService],
    deployments: list[MdlDeployment],
    cards: dict[str, MdlCard],
    cards_lc: dict[str, str] | None = None,
) -> list[dict]:
    def _resolve_card(mid: str | None) -> MdlCard | None:
        if not mid:
            return None
        c = cards.get(mid)
        if c is None and cards_lc:
            resolved = cards_lc.get(mid.lower())
            if resolved:
                c = cards.get(resolved)
        return c

    rows: list[dict] = []
    registered: set[str] = set()
    for svc in services:
        registered.add(svc.service_id)
        dep = next((d for d in deployments if d.service_id == svc.service_id), None)
        # 模型关系统一从该机器+服务的 deployment 派生（mdl_service 不再持有 FK）。
        card_ref = dep.model_card_id if dep else None
        card = _resolve_card(card_ref) if card_ref else None
        fallback_name = dep.model_name if dep else ""
        rows.append(
            {
                "serviceId": svc.service_id,
                "serviceKey": svc.service_key or svc.service_id,
                "source": svc.source or "manual",
                "kind": svc.kind,
                "engine": svc.engine,
                "port": svc.port,
                "endpoint": svc.endpoint,
                "state": svc.state,
                "registered": True,
                "modelCardId": card_ref or "",
                "modelName": card.name if card else (fallback_name or ""),
                "agentState": dep.agent_state if dep else "",
                "verifiedAt": _iso(dep.verified_at) if dep else None,
                "startupParams": dict(dep.startup_params or {}) if dep else {},
                "regInfo": dict(svc.reg_info or {}),
            }
        )
    for dep in deployments:
        if dep.service_id in registered:
            continue
        card = _resolve_card(dep.model_card_id) if dep.model_card_id else None
        rows.append(
            {
                "serviceId": dep.service_id,
                "serviceKey": dep.service_id,
                "source": "agent",
                "kind": "",
                "engine": "",
                "port": None,
                "endpoint": "",
                "state": "",
                "registered": False,
                "modelCardId": dep.model_card_id or "",
                "modelName": card.name if card else (dep.model_name or ""),
                "agentState": dep.agent_state,
                "verifiedAt": _iso(dep.verified_at),
                "startupParams": dict(dep.startup_params or {}),
                "regInfo": {},
            }
        )
    return sorted(rows, key=lambda row: str(row["serviceId"]))


def _param_rows(
    db: Session,
    machine_id: str,
    profile: str,
    expected_cache: _ExpectedCache,
) -> tuple[list[dict], int, int]:
    """参数三态（期望/实测/草稿）与漂移、待下发计数。返回 (全部行, 漂移数, 待下发数)。"""
    reported = {
        row.param_key: row.actual_value
        for row in db.scalars(
            select(CfgMachineValue).where(CfgMachineValue.machine_id == machine_id)
        ).all()
    }
    draft = cfg_machine_config_service.draft_values(db, machine_id)
    expected_all = expected_cache.get(profile) or {}
    rows: list[dict] = []
    drift_count = 0
    pending_count = 0
    for entry in publish_flow_service.entries().values():
        expected, source = expected_all.get(entry.key, (None, None))
        actual = reported.get(entry.key)
        draft_value = draft.get(entry.key)
        state = config_state(expected, actual, draft_value)
        if state == "drift":
            drift_count += 1
        elif state == "pending":
            pending_count += 1
        rows.append(
            {
                "key": entry.key,
                "expected": mask_value(entry.key, expected),
                "actual": mask_value(entry.key, actual),
                "draft": mask_value(entry.key, draft_value),
                "state": state,
                "source": source,
                "effect": entry.effect,
                "applyMode": _apply_mode(entry),
                "scope": resolve_scope(entry),
                "type": entry.type,
                "what": entry.what,
                "drift": state == "drift",
            }
        )
    return rows, drift_count, pending_count


def acked_deploy_at(db: Session, machine_id: str) -> datetime | None:
    """最后一次被 agent 确认（ack）的下发时间；没有 ack → None。"""
    row = db.scalar(
        select(CfgAgentConfigVersion)
        .where(
            CfgAgentConfigVersion.machine_id == machine_id,
            CfgAgentConfigVersion.yaml_hash.startswith("ack:"),
        )
        .order_by(CfgAgentConfigVersion.config_version.desc())
        .limit(1)
    )
    return row.rendered_at if row is not None else None


# ── 列表级 ──────────────────────────────────────────────────────────────────


def list_relation_summaries(db: Session) -> list[dict]:
    """机器列表的关联摘要（每行一份）。批量查询 + 内存拼装，无 N+1。"""
    now = datetime.now(timezone.utc)
    machines = list(db.scalars(select(BasMachine).order_by(BasMachine.machine_id)).all())
    if not machines:
        return []
    ids = [m.machine_id for m in machines]

    snapshots = {
        row.machine_id: row
        for row in db.scalars(
            select(OpsEngineSnapshot).where(OpsEngineSnapshot.machine_id.in_(ids))
        ).all()
    }
    workloads = _group(
        list(db.scalars(select(OpsWorkload).where(OpsWorkload.machine_id.in_(ids))).all()),
        "machine_id",
    )
    services = _group(
        list(db.scalars(select(MdlService).where(MdlService.machine_id.in_(ids))).all()),
        "machine_id",
    )
    deployments = _group(
        list(db.scalars(select(MdlDeployment).where(MdlDeployment.machine_id.in_(ids))).all()),
        "machine_id",
    )
    instances = _group(
        list(db.scalars(select(BasInstance).where(BasInstance.machine_id.in_(ids))).all()),
        "machine_id",
    )
    reported = _group(
        list(
            db.scalars(select(CfgMachineValue).where(CfgMachineValue.machine_id.in_(ids))).all()
        ),
        "machine_id",
    )
    drafts = _group(
        list(db.scalars(select(CfgMachineDraft).where(CfgMachineDraft.machine_id.in_(ids))).all()),
        "machine_id",
    )
    clusters = {row.name: row for row in db.scalars(select(BasCluster)).all()}
    pipelines = {
        row.profile: row
        for row in db.scalars(
            select(CfgPipelineInstance).where(CfgPipelineInstance.is_template.is_(False))
        ).all()
        if row.profile
    }
    templates = {
        row.id: row.name
        for row in db.scalars(
            select(CfgPipelineInstance).where(CfgPipelineInstance.is_template.is_(True))
        ).all()
    }
    cards = {row.model_id: row for row in db.scalars(select(MdlCard)).all()}
    cards_lc = {mid.lower(): mid for mid in cards}
    expected_cache = _ExpectedCache(db)

    rows: list[dict] = []
    for machine in machines:
        mid = machine.machine_id
        profile = agent_config_service.resolve_machine_profile(db, machine, clusters=clusters)
        pipeline_row = pipelines.get(profile)
        snapshot = snapshots.get(mid)
        snap_state = snapshot_state(snapshot, now)
        spec_hash = _graph_summary(snapshot.graph if snapshot else None)["specHash"]
        compare = pipeline_compare(
            snap_state=snap_state,
            spec_hash=spec_hash,
            deployed_at=acked_deploy_at(db, mid),
            reported_at=snapshot.reported_at if snapshot else None,
        )

        machine_values = {row.param_key: row.actual_value for row in reported.get(mid, [])}
        machine_drafts = {row.param_key: row.value for row in drafts.get(mid, [])}
        expected_all = expected_cache.get(profile) or {}
        drift_count = 0
        pending_count = 0
        for key, actual in machine_values.items():
            expected = expected_all.get(key, (None, None))[0]
            if config_state(expected, actual, None) == "drift":
                drift_count += 1
        for key, draft_value in machine_drafts.items():
            expected = expected_all.get(key, (None, None))[0]
            if config_state(expected, None, draft_value) == "pending":
                pending_count += 1

        model_rows = _model_rows(workloads.get(mid, []), deployments.get(mid, []), cards, cards_lc)
        service_rows = _service_rows(services.get(mid, []), deployments.get(mid, []), cards, cards_lc)
        unlinked_models = sum(1 for row in model_rows if not row["inRegistry"])
        unverified_services = sum(
            1
            for row in service_rows
            if row["agentState"]
            and row["agentState"] not in ("unregistered", "ok")
        )
        cluster = clusters.get(machine.cluster_id or "")
        rows.append(
            {
                "machineId": mid,
                "addr": machine.addr,
                "role": machine.role,
                "state": machine.state,
                "gpu": machine.gpu,
                "gpuTotalGb": machine.gpu_total_gb,
                "platform": machine.platform,
                "driver": machine.driver,
                "version": machine.version,
                "agentVersion": machine.agent_version,
                "registryMode": machine.registry_mode,
                "lastSeenAt": _iso(machine.last_seen_at),
                "clusterId": machine.cluster_id or "",
                "profile": profile,
                "instances": {
                    "count": len(instances.get(mid, [])),
                    "ids": sorted(row.instance_id for row in instances.get(mid, [])),
                },
                "pipeline": {
                    "name": pipeline_row.name if pipeline_row else "",
                    "pipelineId": pipeline_row.id if pipeline_row else None,
                    "profile": profile,
                    "schemaVersion": pipeline_row.schema_version if pipeline_row else None,
                    "revision": pipeline_row.revision if pipeline_row else None,
                    "templateId": pipeline_row.template_id if pipeline_row else None,
                    "templateName": templates.get(pipeline_row.template_id)
                    if pipeline_row
                    else None,
                    "source": "profile" if pipeline_row else "",
                },
                "snapshot": {
                    "state": snap_state,
                    "digest": snapshot.digest if snapshot else "",
                    "specHash": spec_hash,
                    "reportedAt": _iso(snapshot.reported_at) if snapshot else None,
                    "generatedAt": snapshot.generated_at if snapshot else "",
                    "pipelineVersion": snapshot.pipeline_version if snapshot else "",
                    "hasCatalog": bool(snapshot and snapshot.catalog),
                    "hasGraph": bool(snapshot and snapshot.graph),
                    "hasEngineInfo": bool(snapshot and snapshot.engine_info),
                },
                "pipelineCompare": compare,
                "models": {
                    "count": len(model_rows),
                    "ids": [row["modelId"] for row in model_rows],
                },
                "services": {
                    "count": len(service_rows),
                    "ids": [row["serviceId"] for row in service_rows],
                },
                "params": {"driftCount": drift_count, "pendingCount": pending_count},
                "cluster": {
                    "name": cluster.name if cluster else "",
                    "registry": cluster.registry if cluster else "",
                    "baselineProfile": cluster.baseline_profile if cluster else "",
                    "memberCount": sum(1 for m in machines if m.cluster_id == machine.cluster_id),
                },
                "badges": relation_badges(
                    machine_state=machine.state,
                    snap_state=snap_state,
                    compare=compare,
                    drift_count=drift_count,
                    pending_count=pending_count,
                    unverified_services=unverified_services,
                    unlinked_models=unlinked_models,
                ),
            }
        )
    return rows


# ── 详情级 ──────────────────────────────────────────────────────────────────


def build_relation_detail(
    db: Session, machine_id: str, *, include_all_params: bool = False
) -> dict:
    """单台机器的完整关联详情（抽屉用）。缺失数据一律 None + 徽标，不伪造。"""
    machine = db.scalar(select(BasMachine).where(BasMachine.machine_id == machine_id))
    if machine is None:
        raise KeyError(machine_id)
    now = datetime.now(timezone.utc)

    clusters = {row.name: row for row in db.scalars(select(BasCluster)).all()}
    profile = agent_config_service.resolve_machine_profile(db, machine, clusters=clusters)
    pipeline_row = db.scalar(
        select(CfgPipelineInstance).where(
            CfgPipelineInstance.profile == profile,
            CfgPipelineInstance.is_template.is_(False),
        )
    )
    template_row = None
    if pipeline_row is not None and pipeline_row.template_id:
        template_row = db.scalar(
            select(CfgPipelineInstance).where(CfgPipelineInstance.id == pipeline_row.template_id)
        )

    snapshot = db.scalar(
        select(OpsEngineSnapshot).where(OpsEngineSnapshot.machine_id == machine_id)
    )
    snap_state = snapshot_state(snapshot, now)
    graph = _graph_summary(snapshot.graph if snapshot else None)
    compare = pipeline_compare(
        snap_state=snap_state,
        spec_hash=graph["specHash"],
        deployed_at=acked_deploy_at(db, machine_id),
        reported_at=snapshot.reported_at if snapshot else None,
    )

    instance_rows = list(
        db.scalars(select(BasInstance).where(BasInstance.machine_id == machine_id)).all()
    )
    workload_rows = list(
        db.scalars(select(OpsWorkload).where(OpsWorkload.machine_id == machine_id)).all()
    )
    service_rows_db = list(
        db.scalars(select(MdlService).where(MdlService.machine_id == machine_id)).all()
    )
    deployment_rows = list(
        db.scalars(select(MdlDeployment).where(MdlDeployment.machine_id == machine_id)).all()
    )
    cards = {row.model_id: row for row in db.scalars(select(MdlCard)).all()}
    cards_lc = {mid.lower(): mid for mid in cards}

    expected_cache = _ExpectedCache(db)
    param_rows, drift_count, pending_count = _param_rows(
        db, machine_id, profile, expected_cache
    )
    shown_params = (
        param_rows
        if include_all_params
        else [row for row in param_rows if row["state"] != "clean" or row["draft"] is not None]
    )

    model_rows = _model_rows(workload_rows, deployment_rows, cards, cards_lc)
    service_rows = _service_rows(service_rows_db, deployment_rows, cards, cards_lc)
    unlinked_models = sum(1 for row in model_rows if not row["inRegistry"])
    unverified_services = sum(
        1
        for row in service_rows
        if row["agentState"]
        and row["agentState"] not in ("unregistered", "ok")
    )
    cluster = clusters.get(machine.cluster_id or "")
    member_count = 0
    if cluster is not None:
        member_count = int(
            db.scalar(
                select(func.count())
                .select_from(BasMachine)
                .where(BasMachine.cluster_id == machine.cluster_id)
            )
            or 0
        )

    return {
        "machine": {
            "machineId": machine.machine_id,
            "addr": machine.addr,
            "role": machine.role,
            "state": machine.state,
            "gpu": machine.gpu,
            "gpuTotalGb": machine.gpu_total_gb,
            "platform": machine.platform,
            "driver": machine.driver,
            "version": machine.version,
            "agentVersion": machine.agent_version,
            "registryMode": machine.registry_mode,
            "lastSeenAt": _iso(machine.last_seen_at),
            "profile": profile,
            "profileSource": "machine"
            if machine.profile
            else ("cluster" if cluster else "default"),
            "pipelineVramGb": machine.pipeline_vram_gb,
            "memUsedGb": machine.mem_used_gb,
            "memTotalGb": machine.mem_total_gb,
            "gpuMemUsedGb": machine.gpu_mem_used_gb,
            "gpuMemTotalGb": machine.gpu_mem_total_gb,
            "collectedAt": machine.collected_at,
        },
        "instances": [
            {
                "instanceId": row.instance_id,
                "baseUrl": row.base_url,
                "clusterId": row.cluster_id,
                "enabled": row.enabled,
                "drainRequested": row.drain_requested,
                "weight": row.weight,
                "labels": dict(row.labels_json or {}),
                "note": "管线归属来自机器 profile，实例仅作展示与下发目标",
            }
            for row in sorted(instance_rows, key=lambda item: item.instance_id)
        ],
        "pipeline": {
            "name": pipeline_row.name if pipeline_row else "",
            "pipelineId": pipeline_row.id if pipeline_row else None,
            "profile": profile,
            "schemaVersion": pipeline_row.schema_version if pipeline_row else None,
            "revision": pipeline_row.revision if pipeline_row else None,
            "templateId": pipeline_row.template_id if pipeline_row else None,
            "templateName": template_row.name if template_row else None,
            "scene": pipeline_row.scene if pipeline_row else None,
            "description": pipeline_row.description if pipeline_row else None,
            "source": "profile" if pipeline_row else "",
            "publishedUnsupported": True,
            "updatedAt": _iso(pipeline_row.updated_at) if pipeline_row else None,
            "updatedBy": pipeline_row.updated_by if pipeline_row else "",
            "compare": compare,
        },
        "snapshot": {
            "state": snap_state,
            "digest": snapshot.digest if snapshot else "",
            "payloadDigest": snapshot.payload_digest if snapshot else "",
            "pipelineVersion": snapshot.pipeline_version if snapshot else "",
            "generatedAt": snapshot.generated_at if snapshot else "",
            "reportedAt": _iso(snapshot.reported_at) if snapshot else None,
            "updatedAt": _iso(snapshot.updated_at) if snapshot else None,
            "catalog": _catalog_summary(snapshot.catalog if snapshot else None),
            "graph": graph,
            "engineInfo": _engine_info_summary(snapshot.engine_info if snapshot else None),
        },
        "models": model_rows,
        "services": service_rows,
        "workloads": [
            {
                "kind": row.kind,
                "engine": row.engine,
                "model": row.model,
                "port": row.port,
                "listenAddr": row.listen_addr,
                "publicAddr": row.public_addr,
                "vramGb": row.vram_gb,
                "healthPath": row.health_path,
                "state": row.state,
                "params": dict(row.params_json or {}),
                "readOnly": True,
            }
            for row in workload_rows
        ],
        "params": {
            "driftCount": drift_count,
            "pendingCount": pending_count,
            "total": len(param_rows),
            "shown": len(shown_params),
            "rows": shown_params,
        },
        "cluster": {
            "name": cluster.name if cluster else "",
            "registry": cluster.registry if cluster else "",
            "baselineProfile": cluster.baseline_profile if cluster else "",
            "policy": cluster.policy if cluster else "",
            "note": cluster.note if cluster else "",
            "memberCount": member_count,
        },
        "badges": relation_badges(
            machine_state=machine.state,
            snap_state=snap_state,
            compare=compare,
            drift_count=drift_count,
            pending_count=pending_count,
            unverified_services=unverified_services,
            unlinked_models=unlinked_models,
        ),
    }