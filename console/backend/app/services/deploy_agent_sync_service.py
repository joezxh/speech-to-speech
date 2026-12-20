"""Deploy 页 Agent 同步：把机器上的 pipeline / 模型 / 服务 / 参数关联落库成快照。

console 绝不直连 agent：三路拉取都走 machine_command 队列，超时/离线只降级，
不伪造数据。每次同步写一行 deploy_agent_sync_run，供前端结果面板与跨 tab
下钻读取。
"""

from __future__ import annotations

import asyncio
import copy
import threading
from typing import Any

from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models.bas_machine import OpsWorkload
from app.models.deploy_agent_sync_run import OpsAgentSyncRun
from app.models.mdl_registry import MdlCard
from app.models.mdl_service import MdlDeployment, MdlService
from app.models.pipe_engine_snapshot import OpsEngineSnapshot
from app.repositories.bas_machine_repository import BasMachineRepository
from app.repositories.cfg_machine_config_repository import CfgMachineConfigRepository
from app.repositories.ops_audit_repository import OpsAuditRepository
from app.services import (
    agent_config_service,
    cfg_machine_config_service,
    command_waiter,
    machine_command_service,
    mdl_registry_sync_service,
    pipe_agent_sync_service,
    publish_flow_service,
)
from app.services.cfg_param_scope import resolve_scope

PIPELINE_INSPECT_KINDS = ("catalog", "graph", "engine_info")

# ---------------------------------------------------------------------------
# 采集进度（进程内注册表）：后端单进程部署（SQLite），按 machine_id 记录当前
# 一次 agent-sync 的阶段推进、百分比与已成功采集条目，供前端 1Hz 轮询渲染。
# 阶段失败不中断流程（沿用已批准的 partial 语义），但会在 stages 中如实标记。
# ---------------------------------------------------------------------------
_PROGRESS_LOCK = threading.Lock()
_PROGRESS: dict[str, dict] = {}

_STAGE_WEIGHTS: dict[str, int] = {
    "pipeline_inspect": 30,
    "model_sync": 30,
    "machine_diagnose": 25,
    "persist": 15,
}


def _percent_of(stages: dict[str, str]) -> int:
    return sum(weight for key, weight in _STAGE_WEIGHTS.items() if stages.get(key) == "done")


def _next_stage(state: dict, stage: str) -> str:
    keys = list(_STAGE_WEIGHTS)
    try:
        index = keys.index(stage)
    except ValueError:
        return state["stage"]
    for key in keys[index + 1 :]:
        if state["stages"].get(key) == "pending":
            return key
    return stage


def _init_progress(machine_id: str) -> None:
    now = utcnow().isoformat()
    with _PROGRESS_LOCK:
        _PROGRESS[machine_id] = {
            "machineId": machine_id,
            "status": "running",
            "stage": "pipeline_inspect",
            "percent": 0,
            "startedAt": now,
            "updatedAt": now,
            "stages": {key: "pending" for key in _STAGE_WEIGHTS},
            "items": [],
            "error": None,
            "runId": None,
        }


def _advance_progress(
    machine_id: str,
    stage: str,
    stage_status: str,
    *,
    item: dict | None = None,
    error: dict | None = None,
    status: str | None = None,
    run_id: int | None = None,
) -> None:
    """推进一个阶段：done/failed 后阶段指针移到下一个 pending 阶段。"""

    def mutate(state: dict) -> None:
        state["stages"][stage] = stage_status
        if status is not None:
            state["status"] = status
        if item is not None:
            state["items"] = [*state["items"], item]
        if error is not None:
            state["error"] = error
        if run_id is not None:
            state["runId"] = run_id

    with _PROGRESS_LOCK:
        state = _PROGRESS.get(machine_id)
        if state is None:
            return
        mutate(state)
        if stage_status in ("done", "failed"):
            state["stage"] = _next_stage(state, stage)
        state["percent"] = _percent_of(state["stages"])
        state["updatedAt"] = utcnow().isoformat()


def _stage_item(stage: str, data: dict) -> dict:
    return {"stage": stage, "ok": True, "at": utcnow().isoformat(), "data": data}


def progress_of(machine_id: str) -> dict | None:
    """当前/最近一次同步的进度快照；无记录返回 None（进程重启后为空）。"""
    with _PROGRESS_LOCK:
        state = _PROGRESS.get(machine_id)
        return copy.deepcopy(state) if state is not None else None


def _wait(command_id: str, timeout_s: float) -> dict | None:
    return asyncio.run(command_waiter.command_waiter.wait(command_id, timeout_s))


def _clamp_timeout(timeout_s: float) -> float:
    return max(5.0, min(60.0, float(timeout_s)))


def _pull_pipeline_inspect(
    db: Session, machine_id: str, timeout_s: float
) -> tuple[dict | None, str | None]:
    """机器级 pipeline_inspect：下发后等回执，成功则把 catalog/graph/engine_info 落快照。"""
    try:
        command = machine_command_service.issue(
            db,
            machine_id,
            "pipeline_inspect",
            actor="deploy-agent-sync",
            ttl_s=max(10, int(timeout_s) + 2),
        )
    except (KeyError, ValueError) as exc:
        return None, str(exc)
    report = _wait(command["command_id"], timeout_s)
    if report is None:
        return None, "agent_timeout"
    if not report.get("ok", True):
        return None, str(report.get("error") or "agent_error")
    result = report.get("result")
    result = result if isinstance(result, dict) else {}
    digest = str(result.get("digest") or result.get("pipeline_digest") or "")
    for kind in PIPELINE_INSPECT_KINDS:
        payload = result.get(kind)
        if isinstance(payload, dict):
            try:
                pipe_agent_sync_service.handle_report(db, machine_id, kind, digest, payload)
            except Exception as exc:  # noqa: BLE001 - 快照落库失败不阻断同步
                logger.warning("agent sync persist snapshot {} on {} failed: {}", kind, machine_id, exc)
                db.rollback()
    return result, None


def _pull_model_sync(
    db: Session, machine_id: str, timeout_s: float
) -> tuple[dict | None, str | None]:
    """采集模型卡片（限定本机）；超时/失败降级，不抛异常。"""
    try:
        out = mdl_registry_sync_service.sync_all(db, machine_ids=[machine_id], timeout_s=timeout_s)
    except Exception as exc:  # noqa: BLE001
        logger.warning("agent sync model sync on {} failed: {}", machine_id, exc)
        db.rollback()
        return None, str(exc)
    degraded = out.get("degraded") or []
    reason: str | None = None
    if machine_id in degraded:
        reason = "agent_timeout"
    elif degraded:
        reason = "partial:" + ",".join(str(item) for item in degraded)
    return out, reason


def _pull_machine_diagnose(
    db: Session, machine_id: str, timeout_s: float
) -> tuple[dict | None, str | None]:
    """机器级 machine_diagnose：拉取 pipeline 模型/参数/资源与部署信息。"""
    try:
        command = machine_command_service.issue(
            db, machine_id, "machine_diagnose", actor="deploy-agent-sync", ttl_s=45
        )
    except (KeyError, ValueError) as exc:
        return None, str(exc)
    report = _wait(command["command_id"], timeout_s)
    if report is None:
        return None, "agent_timeout"
    if not report.get("ok", True):
        return None, str(report.get("error") or "agent_error")
    result = report.get("result")
    return (result if isinstance(result, dict) else {}), None


def _model_ids_from(value: Any) -> list[str]:
    out: list[str] = []
    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                mid = item.get("modelId") or item.get("model") or item.get("id") or item.get("model_id")
            else:
                mid = item
            if mid:
                out.append(str(mid))
    return out


def _extract_params_from_diagnose(diagnose_result: Any) -> dict[str, Any]:
    """从 machine_diagnose 回执里提取 stage param 键值字典。

    优先级：machine_diagnose.pipeline.params（engine flatten 全量，最权威）
    → machine_diagnose.deployment.runtime（YAML/supervisor 运行时）。
    两处均为 dict[str, any]，均 merge（后命中覆盖前命中同键）。
    """
    if not isinstance(diagnose_result, dict):
        return {}
    out: dict[str, Any] = {}

    # 来源 1: machine_diagnose.pipeline.params
    diag_pipeline = diagnose_result.get("pipeline")
    if isinstance(diag_pipeline, dict):
        p1 = diag_pipeline.get("params")
        if isinstance(p1, dict):
            out.update(p1)

    # 来源 2: machine_diagnose.deployment.runtime
    diag_deploy = diagnose_result.get("deployment")
    if isinstance(diag_deploy, dict):
        runtime = diag_deploy.get("runtime")
        if isinstance(runtime, dict):
            out.update(runtime)

    return out


def _persist_actual_params(db: Session, machine_id: str, diagnose_result: Any) -> dict[str, Any]:
    """把 machine_diagnose.pipeline.params 过滤后 upsert 进 CfgMachineValue，
    并清理本次未覆盖的 stale 行。返回 {written, stale_deleted}（异常时含 error 键）。
    """
    raw_params = _extract_params_from_diagnose(diagnose_result)

    # 过滤 stage param 键（复用 _build_associations 同一口径）
    _NON_PARAM_PREFIXES = ("pipelines.", "runtime.")
    _NON_PARAM_KEYS = {"models"}

    def _is_stage_param_key(k: str) -> bool:
        if k in _NON_PARAM_KEYS:
            return False
        for p in _NON_PARAM_PREFIXES:
            if k.startswith(p):
                return False
        return True

    stage_params = {
        str(k): v for k, v in raw_params.items()
        if _is_stage_param_key(str(k))
    }

    # 过滤密钥类键
    safe_params = agent_config_service.secret_keys_filtered(stage_params)

    written = 0
    stale_deleted = 0
    try:
        repo = CfgMachineConfigRepository(db)
        existing_keys = repo.keys_of(machine_id)
        filtered_keys = set(safe_params.keys())

        # 先删 stale（本次拉取值以外的旧行）
        stale = existing_keys - filtered_keys
        if stale:
            from app.models.cfg_machine_config import CfgMachineValue  # noqa: PLC0415
            db.query(CfgMachineValue).filter(
                CfgMachineValue.machine_id == machine_id,
                CfgMachineValue.param_key.in_(stale),
            ).delete(synchronize_session=False)
            stale_deleted = len(stale)

        # 再 upsert 本次拉到的键
        if safe_params:
            written = repo.upsert_report(machine_id, safe_params)
        db.commit()
    except Exception as exc:  # noqa: BLE001
        logger.error(f"persist_actual_params failed for {machine_id}: {exc}")
        db.rollback()
        return {"written": 0, "stale_deleted": stale_deleted, "error": str(exc)[:256]}

    return {"written": written, "stale_deleted": stale_deleted}


def _verify_catalog_vs_actual(db: Session, machine_id: str) -> dict[str, Any]:
    """catalog entries() 与 CfgMachineValue 实际键集合的差集校验。"""
    try:
        catalog = publish_flow_service.entries()
        catalog_keys = set(catalog.keys())
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"verify_catalog_vs_actual: entries() failed: {exc}")
        catalog_keys = set()

    actual_keys = CfgMachineConfigRepository(db).keys_of(machine_id)

    uncovered_catalog = sorted(catalog_keys - actual_keys)   # catalog 有 pipeline 没配
    unmapped_params = sorted(actual_keys - catalog_keys)     # pipeline 有 catalog 没声明

    # 漂移计数
    try:
        drift_count = cfg_machine_config_service.drift(db, machine_id)["drift_count"]
    except Exception:  # noqa: BLE001
        drift_count = 0

    return {
        "catalog_total": len(catalog_keys),
        "actual_reported": len(actual_keys),
        "uncovered_catalog": uncovered_catalog,
        "unmapped_params": unmapped_params,
        "drift_count": drift_count,
    }


def _build_associations(
    db: Session,
    machine_id: str,
    pipeline_result: dict | None,
    diagnose_result: dict | None,
    model_sync: dict | None,
) -> tuple[dict, dict]:
    """纯函数：把 DB 行 + 三路拉取结果拼成 Node→pipeline→[模型/参数/服务] 映射。"""
    try:
        catalog = publish_flow_service.entries()
    except Exception:  # noqa: BLE001 - 目录未挂载时按空目录处理，不阻断关联构建
        catalog = {}
    catalog_keys = set(catalog.keys())

    cards = {row.model_id: row for row in db.scalars(select(MdlCard)).all()}
    cards_lc = {mid.lower(): mid for mid in cards}
    services = list(db.scalars(select(MdlService).where(MdlService.machine_id == machine_id)).all())
    service_ids = {s.service_id for s in services}
    deployments = list(
        db.scalars(select(MdlDeployment).where(MdlDeployment.machine_id == machine_id)).all()
    )
    snap = db.scalar(select(OpsEngineSnapshot).where(OpsEngineSnapshot.machine_id == machine_id))
    workloads = list(
        db.scalars(
            select(OpsWorkload).where(
                OpsWorkload.machine_id == machine_id, OpsWorkload.kind == "pipeline"
            )
        ).all()
    )

    def _resolve_card_id(raw: str) -> str:
        if raw in cards:
            return raw
        lc = raw.lower()
        if lc in cards_lc:
            return cards_lc[lc]
        return raw

    # ---- 模型：workload 声明 + diagnose 上报 ----
    # pipeline workload.model 是 agent 用 " · " 拼接的子模型集合（pipeline_inspect.py:197），
    # 粒度与 mdl_card 不一致。先尝试原始串匹配（兼容未来 pipeline 级卡片），
    # 匹配不上再按分隔符拆分，逐个子模型去注册表查（exact → lower-case 归一 fallback）。
    reported_models: dict[str, str] = {}
    for w in workloads:
        model = (w.model or "").strip()
        if not model:
            continue
        if model in cards:
            reported_models.setdefault(model, "workload")
        else:
            for token in model.split(" · "):
                token = token.strip()
                if token:
                    reported_models.setdefault(token, "workload")
    diag = diagnose_result if isinstance(diagnose_result, dict) else {}
    diag_pipeline = diag.get("pipeline") if isinstance(diag.get("pipeline"), dict) else None
    if diag_pipeline is not None:
        for mid in _model_ids_from(diag_pipeline.get("models")):
            reported_models.setdefault(mid, "diagnose")

    models_out: list[dict] = []
    unregistered_models: list[str] = []
    for mid in sorted(reported_models):
        resolved_id = _resolve_card_id(mid)
        card = cards.get(resolved_id)
        in_registry = card is not None
        if not in_registry:
            unregistered_models.append(mid)
        models_out.append(
            {
                "modelId": mid,
                "resolvedId": resolved_id if resolved_id != mid else "",
                "inRegistry": in_registry,
                "kind": card.kind if card else "",
                "name": card.name if card else "",
                "services": sorted(
                    {d.service_id for d in deployments if d.model_card_id in (mid, resolved_id)}
                ),
            }
        )

    # ---- 参数：workload params_json + diagnose pipeline.params ----
    # agent 上报的 config.yaml 扁平化里混有 pipeline/runtime/top-level 配置键，
    # 这些不是 stage 级参数，catalog 不覆盖，同步时应过滤掉。
    _NON_PARAM_PREFIXES = ("pipelines.", "runtime.")
    _NON_PARAM_KEYS = {"models"}

    def _is_stage_param_key(k: str) -> bool:
        if k in _NON_PARAM_KEYS:
            return False
        for p in _NON_PARAM_PREFIXES:
            if k.startswith(p):
                return False
        return True

    param_sources: dict[str, set[str]] = {}
    for w in workloads:
        pj = w.params_json if isinstance(w.params_json, dict) else {}
        for key in pj:
            k = str(key)
            if _is_stage_param_key(k):
                param_sources.setdefault(k, set()).add("workload")
    if diag_pipeline is not None:
        dparams = diag_pipeline.get("params")
        if isinstance(dparams, dict):
            for key in dparams:
                k = str(key)
                if _is_stage_param_key(k):
                    param_sources.setdefault(k, set()).add("diagnose")
    unmapped_params = sorted(k for k in param_sources if k not in catalog_keys)
    params_out: list[dict] = []
    for key in sorted(param_sources):
        entry = catalog.get(key)
        scope = resolve_scope(entry) if entry is not None else "global"
        params_out.append({"key": key, "inCatalog": key in catalog_keys, "scope": scope})

    # ---- pipeline（workload 行） ----
    pipelines_out: list[dict] = []
    for w in workloads:
        pj = w.params_json if isinstance(w.params_json, dict) else {}
        pipelines_out.append(
            {
                "id": f"pipeline:{w.engine}:{w.port or ''}",
                "engine": w.engine,
                "model": w.model,
                "port": w.port,
                "state": w.state,
                "vramGb": w.vram_gb,
                "params": sorted(pj.keys()),
            }
        )

    # ---- 服务：注册表 + 部署三元组里游离的 ----
    # 模型关系已下沉到 mdl_deployment：同机同服务取一条部署作为模型来源。
    dep_by_service: dict[str, MdlDeployment] = {}
    for d in deployments:
        dep_by_service.setdefault(d.service_id, d)
    services_out: list[dict] = []
    seen_services: set[str] = set()
    for s in services:
        seen_services.add(s.service_id)
        dep = dep_by_service.get(s.service_id)
        model_ref = dep.model_card_id if dep else None
        services_out.append(
            {
                "serviceId": s.service_id,
                "serviceKey": s.service_key or s.service_id,
                "source": s.source or "manual",
                "inRegistry": True,
                "kind": s.kind,
                "engine": s.engine,
                "modelId": model_ref or "",
                "modelName": (dep.model_name if dep else "") or model_ref or "",
                "state": s.state,
                "port": s.port,
            }
        )
    unregistered_services: list[str] = []
    for d in deployments:
        if d.service_id in seen_services:
            continue
        seen_services.add(d.service_id)
        unregistered_services.append(d.service_id)
        services_out.append(
            {
                "serviceId": d.service_id,
                "serviceKey": d.service_id,
                "source": "agent",
                "inRegistry": False,
                "modelId": d.model_card_id,
                "modelName": d.model_name or d.model_card_id or "",
                "state": d.agent_state,
            }
        )

    associations = {
        "machineId": machine_id,
        "pipelines": pipelines_out,
        "models": models_out,
        "services": services_out,
        "params": params_out,
        "snapshot": (
            {
                "pipelineVersion": snap.pipeline_version,
                "digest": snap.digest,
                "state": snap.state,
                "generatedAt": snap.generated_at or None,
                "reportedAt": snap.reported_at.isoformat() if snap and snap.reported_at else None,
            }
            if snap is not None
            else None
        ),
    }
    missing = {
        "unregisteredModels": unregistered_models,
        "unregisteredServices": sorted(set(unregistered_services)),
        "unmappedParams": unmapped_params,
    }
    return associations, missing


def _run_to_dict(row: OpsAgentSyncRun) -> dict:
    return {
        "id": row.id,
        "machineId": row.machine_id,
        "status": row.status,
        "actor": row.actor,
        "summary": row.summary or {},
        "associations": row.associations or {},
        "missing": row.missing or {},
        "degraded": row.degraded or {},
        "errors": row.errors or [],
        "startedAt": row.started_at.isoformat() if row.started_at else None,
        "finishedAt": row.finished_at.isoformat() if row.finished_at else None,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
    }


def run_agent_sync(
    db: Session,
    machine_id: str,
    *,
    actor: str,
    role: str = "",
    timeout_s: float = 30.0,
) -> dict:
    """执行一次 Agent 同步并落库；返回序列化后的运行记录。

    各阶段推进同步写入进程内进度注册表（`progress_of` 读取），供前端轮询。
    阶段失败沿用 partial 语义继续执行，但在进度 stages 中如实标记 failed。
    """
    if BasMachineRepository(db).get(machine_id) is None:
        raise KeyError(machine_id)
    timeout_s = _clamp_timeout(timeout_s)
    started_at = utcnow()
    _init_progress(machine_id)

    current_stage = "pipeline_inspect"
    try:
        errors: list[str] = []
        _advance_progress(machine_id, "pipeline_inspect", "running")
        pipeline_result, pipe_degraded = _pull_pipeline_inspect(db, machine_id, timeout_s)
        if pipe_degraded:
            errors.append(f"pipeline_inspect: {pipe_degraded}")
            _advance_progress(machine_id, "pipeline_inspect", "failed")
        else:
            digest = str(
                (pipeline_result or {}).get("digest")
                or (pipeline_result or {}).get("pipeline_digest")
                or ""
            )
            _advance_progress(
                machine_id,
                "pipeline_inspect",
                "done",
                item=_stage_item("pipeline_inspect", {"digest": digest[:12] or "-"}),
            )

        current_stage = "model_sync"
        _advance_progress(machine_id, "model_sync", "running")
        model_sync, model_degraded = _pull_model_sync(db, machine_id, timeout_s)
        if model_degraded:
            errors.append(f"model_sync: {model_degraded}")
            _advance_progress(machine_id, "model_sync", "failed")
        else:
            model_summary = (
                ((model_sync or {}).get("summary") or {}) if isinstance(model_sync, dict) else {}
            )
            _advance_progress(
                machine_id,
                "model_sync",
                "done",
                item=_stage_item(
                    "model_sync",
                    {
                        "added": list(model_summary.get("added") or []),
                        "changed": list(model_summary.get("changed") or []),
                    },
                ),
            )

        current_stage = "machine_diagnose"
        _advance_progress(machine_id, "machine_diagnose", "running")
        diagnose_result, diag_degraded = _pull_machine_diagnose(db, machine_id, timeout_s)
        if diag_degraded:
            errors.append(f"machine_diagnose: {diag_degraded}")
            _advance_progress(machine_id, "machine_diagnose", "failed")
        else:
            diag = diagnose_result if isinstance(diagnose_result, dict) else {}
            diag_pipeline = diag.get("pipeline") if isinstance(diag.get("pipeline"), dict) else None
            diag_models = len(_model_ids_from(diag_pipeline.get("models"))) if diag_pipeline else 0
            diag_raw_params = diag_pipeline.get("params") if diag_pipeline else None
            diag_params = len(diag_raw_params) if isinstance(diag_raw_params, dict) else 0
            _advance_progress(
                machine_id,
                "machine_diagnose",
                "done",
                item=_stage_item("machine_diagnose", {"models": diag_models, "params": diag_params}),
            )
            # 采集顺带刷新机器硬件快照：驱动版本 + 显存水位（含 pipeline 进程占用）。
            # 复用心跳同一落库口径；采集失败 resources={} 时保留上一轮真值。
            if diag.get("resources"):
                from app.services.ops_agent_registry_service import (  # noqa: PLC0415
                    apply_machine_resources,
                )

                machine_row = BasMachineRepository(db).get(machine_id)
                if machine_row is not None:
                    apply_machine_resources(machine_row, diag["resources"], diag.get("deployment"))
                    db.commit()

        current_stage = "persist"
        _advance_progress(machine_id, "persist", "running")

        # ---- 1. persist actual params ----
        try:
            persist_info = _persist_actual_params(db, machine_id, diagnose_result)
            if "error" in persist_info:
                errors.append(f"persist_actual: {persist_info['error']}")
        except Exception as exc:  # noqa: BLE001
            persist_info = {"written": 0, "stale_deleted": 0}
            errors.append(f"persist_actual: {type(exc).__name__}: {exc}")

        # ---- 2. verify catalog vs actual ----
        try:
            verify_info = _verify_catalog_vs_actual(db, machine_id)
        except Exception as exc:  # noqa: BLE001
            verify_info = {
                "catalog_total": 0, "actual_reported": 0,
                "uncovered_catalog": [], "unmapped_params": [], "drift_count": 0,
            }
            errors.append(f"verify_catalog: {type(exc).__name__}: {exc}")

        # ---- 3. 构建 associations（已有）----
        associations, missing = _build_associations(
            db, machine_id, pipeline_result, diagnose_result, model_sync
        )
        # 把 verify 结果合并进 missing
        missing["uncoveredCatalog"] = verify_info["uncovered_catalog"]
        # associations.params 追加 hasActual 字段（让前端能展示"有/无 actual"）
        actual_keys_now = CfgMachineConfigRepository(db).keys_of(machine_id)
        for p in associations["params"]:
            p["hasActual"] = p["key"] in actual_keys_now
        degraded = {
            "pipelineInspect": pipe_degraded,
            "modelSync": model_degraded,
            "machineDiagnose": diag_degraded,
        }
        any_degraded = any(degraded.values())
        any_missing = any(missing.values())
        any_uncovered = len(verify_info["uncovered_catalog"]) > 0
        pulls_ok = sum(1 for reason in degraded.values() if not reason)
        if not any_degraded and not any_missing and not any_uncovered:
            status = "ok"
        elif pulls_ok == 0:
            status = "failed"
        else:
            status = "partial"

        model_summary = (
            ((model_sync or {}).get("summary") or {}) if isinstance(model_sync, dict) else {}
        )
        summary = {
            "pipelines": len(associations["pipelines"]),
            "models": len(associations["models"]),
            "services": len(associations["services"]),
            "params": len(associations["params"]),
            "catalogTotal": verify_info["catalog_total"],
            "uncoveredCatalog": len(verify_info["uncovered_catalog"]),
            "driftCount": verify_info["drift_count"],
            "persistWritten": persist_info.get("written", 0),
            "persistStaleDeleted": persist_info.get("stale_deleted", 0),
            "missing": {key: len(value) for key, value in missing.items()},
            "modelSync": {
                "added": list(model_summary.get("added") or []),
                "changed": list(model_summary.get("changed") or []),
                "drift": len(model_summary.get("drift") or []),
            },
        }

        finished_at = utcnow()
        row = OpsAgentSyncRun(
            machine_id=machine_id,
            status=status,
            actor=actor,
            summary=summary,
            associations=associations,
            missing=missing,
            degraded=degraded,
            errors=errors,
            started_at=started_at,
            finished_at=finished_at,
            created_at=finished_at,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    except Exception as exc:  # noqa: BLE001 - 兜底：把失败环节写进进度后原样上抛
        _advance_progress(
            machine_id,
            current_stage,
            "failed",
            error={"stage": current_stage, "message": str(exc)},
            status="failed",
        )
        try:
            db.rollback()
        except Exception:  # noqa: BLE001 - rollback 本身炸了也别吞原始异常
            pass
        raise

    first_failed_stage = next(
        (
            key
            for key, reason in (
                ("pipeline_inspect", pipe_degraded),
                ("model_sync", model_degraded),
                ("machine_diagnose", diag_degraded),
            )
            if reason
        ),
        None,
    )
    _advance_progress(
        machine_id,
        "persist",
        "done",
        item=_stage_item(
            "persist",
            {
                "pipelines": summary["pipelines"],
                "models": summary["models"],
                "services": summary["services"],
                "params": summary["params"],
            },
        ),
        error=(
            {"stage": first_failed_stage or "persist", "message": "; ".join(errors)}
            if status == "failed"
            else None
        ),
        status="done" if status != "failed" else "failed",
        run_id=row.id,
    )

    duration = (finished_at - started_at).total_seconds()
    OpsAuditRepository(db).record(
        actor=actor,
        role=role or "",
        action="machine.agent_sync",
        profile=machine_id,
        fields=["status", "missing"],
        result=status,
        duration_s=float(duration),
    )
    return _run_to_dict(row)


def latest_run(db: Session, machine_id: str) -> dict | None:
    """最近一次同步记录；没有则返回 None。"""
    row = db.scalar(
        select(OpsAgentSyncRun)
        .where(OpsAgentSyncRun.machine_id == machine_id)
        .order_by(OpsAgentSyncRun.id.desc())
        .limit(1)
    )
    return _run_to_dict(row) if row is not None else None