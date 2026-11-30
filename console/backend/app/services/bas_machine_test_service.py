"""机器测试编排：注册态快照 → agent 诊断回执 → 复用现有表落库 → 步骤汇总。

console 不直连 pipeline：诊断经 machine_command 队列下发，agent 在本机采集后
经既有 agent 端点上报快照/日志与命令回执；本服务只消费回执并写现有表，
不新增表、不伪造采集失败的数据。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.repositories.ops_audit_repository import OpsAuditRepository
from app.repositories.bas_machine_repository import BasMachineRepository
from app.services import ops_agent_registry_service, command_waiter, machine_command_service, bas_machine_service

# 与 agent/pipeline_inspect.enrich_workload 同一口径：服务类型 → 配置块。
SERVICE_BLOCK = {"asr": "stt", "stt": "stt", "llm": "llm", "tts": "tts", "vad": "vad"}
# 与 param_machine_workload.model 列宽（varchar(512)）保持一致。
MODEL_FIELD_MAX = 512
RESOURCE_FIELDS = (
    "cpu_pct", "load_avg", "mem_total_gb", "mem_used_gb", "mem_pct",
    "gpu_util_pct", "gpu_mem_used_gb", "gpu_mem_total_gb", "pipeline_vram_gb",
    "collected_at",
)


def workload_patches(rows: list[Any], report: dict) -> dict[tuple[str, int | None], dict]:
    """按 (kind, port) 生成采集字段补丁；未匹配服务不写，不改人工声明字段。"""
    pipeline = dict(report.get("pipeline") or {})
    models = dict(pipeline.get("models") or {})
    params = dict(pipeline.get("params") or {})
    vram = pipeline.get("vram_gb")
    patches: dict[tuple[str, int | None], dict] = {}
    for row in rows:
        block = SERVICE_BLOCK.get(row.kind)
        if block:
            patch: dict[str, Any] = {
                "params_json": {
                    key.split(".", 1)[1]: value
                    for key, value in params.items()
                    if key.startswith(f"{block}.")
                }
            }
            if not row.model and models.get(block):
                patch["model"] = str(models[block])[:MODEL_FIELD_MAX]
        elif row.kind == "pipeline":
            patch = {
                "model": " · ".join(str(value) for value in models.values())[:MODEL_FIELD_MAX],
                "params_json": {**params, "models": models},
            }
            if vram is not None:
                patch["vram_gb"] = vram
        else:
            continue
        patches[(row.kind, row.port)] = patch
    return patches


def apply_diagnostics(db: Session, machine_id: str, report: dict) -> dict:
    """把诊断回执写入现有表；日志由 agent 单独上报落文件，此处只记计数。"""
    repo = BasMachineRepository(db)
    row = repo.get(machine_id)
    if row is None:
        raise KeyError(machine_id)

    ops_agent_registry_service.apply_machine_resources(
        row, report.get("resources") or {}, report.get("deployment")
    )
    db.commit()
    patched = repo.patch_workload_diagnostics(
        machine_id, workload_patches(repo.list_ops_workloads(machine_id), report)
    )
    OpsAuditRepository(db).record(
        actor="system-diagnose",
        role="",
        action="machine.test.apply",
        profile=machine_id,
        fields=["resources", "deployment", "workloads"],
    )
    return {"applied": True, "resources": bool(report.get("resources")), "workloads": patched}


def diagnostic_detail(report: dict | None) -> dict | None:
    """面板详情：只带摘要与计数，不含完整日志/目录/运行图/密钥。"""
    if not report:
        return None
    connectivity = dict(report.get("connectivity") or {})
    pipeline = dict(report.get("pipeline") or {})
    resources = dict(report.get("resources") or {})
    logs = dict(report.get("logs") or {})
    errors = report.get("errors") or {}
    return {
        "connectivity": {
            "ok": bool(connectivity.get("ok")),
            "reachable": connectivity.get("reachable"),
            "error": str(connectivity.get("error") or "")[:256],
        },
        "models": dict(pipeline.get("models") or {}),
        "paramsCount": len(pipeline.get("params") or {}),
        "vramGb": pipeline.get("vram_gb"),
        "resources": {
            key: resources[key]
            for key in RESOURCE_FIELDS
            if resources.get(key) is not None
        },
        "deploymentCounts": {
            "runtime": len(dict((report.get("deployment") or {}).get("runtime") or {})),
            "declared": len(dict((report.get("deployment") or {}).get("declared") or {})),
        },
        "logs": {
            "sources": list(logs.get("sources") or []),
            "lines": int(logs.get("lines") or 0),
            "bytes": int(logs.get("bytes") or 0),
            "uploaded": int(logs.get("uploaded") or 0),
        },
        "digest": str(report.get("digest") or ""),
        "reportedKinds": list(report.get("reported_kinds") or []),
        "errors": {key: str(value)[:256] for key, value in errors.items()},
    }


def build_steps(
    state: dict,
    report: dict | None,
    persisted: dict,
    *,
    simulate: bool,
    error: str = "",
) -> list[dict]:
    """五步状态：注册 → Agent 握手 → 联通性 → 采集 → 落库。"""
    steps = [
        {
            "key": "registration",
            "label": "向注册中心登记",
            "state": "pass",
            "detail": {"tokenIssued": state["tokenIssued"]},
        },
        {
            "key": "handshake",
            "label": "Agent 握手 · 心跳 · 版本上报",
            "state": "pass" if state["tokenIssued"] and state["heartbeatSeen"] else "pending",
            "detail": {
                "agentVersion": state["agentVersion"],
                "protocolVersion": state["protocolVersion"],
                "lastSeen": state["lastSeen"],
            },
        },
    ]
    if simulate:
        reason = error or "simulated agent failure"
    elif report is None:
        reason = error or "no agent report"
    else:
        reason = ""

    if reason:
        return steps + [
            {"key": "connectivity", "label": "Agent 联通性探测", "state": "fail", "detail": {"reason": reason}},
            {"key": "collection", "label": "配置与资源采集", "state": "fail", "detail": {}},
            {"key": "persist", "label": "日志与落库", "state": "fail", "detail": {}},
        ]

    connectivity = dict(report.get("connectivity") or {})
    pipeline = dict(report.get("pipeline") or {})
    deployment = dict(report.get("deployment") or {})
    collection_ok = bool(
        pipeline.get("ok") or deployment.get("ok") or report.get("resources")
    )
    return steps + [
        {
            "key": "connectivity",
            "label": "Agent 联通性探测",
            "state": "pass" if connectivity.get("ok") else "fail",
            "detail": {
                "reachable": connectivity.get("reachable"),
                "error": str(connectivity.get("error") or "")[:256],
            },
        },
        {
            "key": "collection",
            "label": "配置与资源采集",
            "state": "pass" if collection_ok else "fail",
            "detail": {
                "models": len(pipeline.get("models") or {}),
                "params": len(pipeline.get("params") or {}),
                "resourceFields": len(report.get("resources") or {}),
            },
        },
        {
            "key": "persist",
            "label": "日志与落库",
            "state": "pass" if persisted.get("applied") else "fail",
            "detail": {
                "workloads": int(persisted.get("workloads") or 0),
                "resources": bool(persisted.get("resources")),
            },
        },
    ]


async def run_test(
    db: Session,
    machine_id: str,
    *,
    actor: str,
    simulate: bool = False,
    timeout_s: float = 15.0,
) -> dict:
    """异步编排：下发 machine_diagnose → 等待回执 → 落库 → 汇总步骤。"""
    state = bas_machine_service.registration_state(db, machine_id)
    command_id = ""
    report: dict | None = None
    persisted: dict = {"applied": False, "resources": False, "workloads": 0}
    error = ""

    if simulate:
        error = "simulated agent failure"
    else:
        try:
            command = machine_command_service.issue(
                db,
                machine_id,
                "machine_diagnose",
                actor=actor,
                ttl_s=max(int(timeout_s) + 10, 30),
            )
            command_id = str(command["command_id"])
        except (KeyError, ValueError) as exc:
            error = str(exc)
        else:
            receipt = await command_waiter.command_waiter.wait(command_id, timeout_s)
            if receipt is None:
                error = "agent timeout"
            else:
                report = dict(receipt.get("result") or {})
                if not receipt.get("ok") and not error:
                    error = str(receipt.get("error") or "agent error")
                if report:
                    try:
                        persisted = apply_diagnostics(db, machine_id, report)
                    except (KeyError, ValueError) as exc:
                        error = f"persist failed: {exc}"

    steps = build_steps(state, report, persisted, simulate=simulate, error=error)
    OpsAuditRepository(db).record(
        actor=actor,
        role="",
        action="machine.test",
        profile=machine_id,
        fields=["command_id", "ok"],
        request_id=command_id,
        result="ok" if all(step["state"] == "pass" for step in steps) else "failed",
    )
    return {
        "machineId": machine_id,
        "ok": all(step["state"] == "pass" for step in steps),
        "steps": steps,
        "diagnostics": diagnostic_detail(report),
        "commandId": command_id,
        "error": error[:512],
    }
