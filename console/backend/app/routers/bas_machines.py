"""机器管理面 M1–M9（spec 2026-11-17 §7.2.2；用户 JWT + console:machine:* 权限码）。

M8 三步注册测试与 M9 自动注册走 console:machine:create（建档动作同权）。
审计已在 machine_service 落（machine.create/update/delete），路由层不重复记。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.core.errors import ApiError
from app.core.permissions import require_permission
from app.core.security import CurrentUser
from app.deps import DbSession
from app.models.bas_instance import BasInstance
from app.models.bas_machine import BasMachine
from app.models.pipe_engine_snapshot import OpsEngineSnapshot
from app.repositories.bas_machine_repository import BasMachineRepository
from app.schemas.common import iso_utc, ok
from app.schemas.bas_machine import (
    BasAutoRegisterIn,
    OpsMachineCommandIn,
    BasMachineCreate,
    BasMachineDeployIn,
    BasMachineDraftPut,
    BasMachineDraftRemoveKeys,
    BasMachineTestIn,
    BasMachineUpdate,
    BasRegisterTestIn,
    BasWorkloadsPut,
)
from app.services import agent_config_service, machine_command_service, cfg_machine_config_service, bas_machine_service, bas_machine_test_service, command_waiter
from app.services import deploy_agent_sync_service


def _command_out(row: dict) -> dict:
    """命令记录出参走 camelCase（与机器面其余端点一致），时间统一 ISO UTC。"""
    return {
        "commandId": row["command_id"],
        "machineId": row["machine_id"],
        "kind": row["kind"],
        "payload": row["payload"],
        "status": row["status"],
        "result": row["result"],
        "error": row["error"],
        "expiresAt": iso_utc(row["expires_at"]),
        "dispatchedAt": iso_utc(row["dispatched_at"]),
        "finishedAt": iso_utc(row["finished_at"]),
        "createdAt": iso_utc(row["created_at"]),
    }

router = APIRouter(prefix="/api/v1/machines", tags=["machines"])


# 管线管理（设计 2026-12-01 §5.4）：机器 ↔ 管线关联聚合。
# 静态路由必须注册在 /{machine_id} 动态段之前。
@router.get("/pipeline-overview")
def list_machines_pipeline_overview(
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:query")),
):
    from app.services import machine_pipeline_overview_service  # noqa: PLC0415

    return ok(machine_pipeline_overview_service.list_overviews(db))


@router.get("/{machine_id}/pipeline-overview")
def get_machine_pipeline_overview(
    machine_id: str,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:query")),
):
    from app.services import machine_pipeline_overview_service  # noqa: PLC0415

    machine = db.scalar(
        select(BasMachine).where(BasMachine.machine_id == machine_id)
    )
    if machine is None:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404)
    return ok(machine_pipeline_overview_service.build_overview(db, machine))


# 机器关联视图（2026-12-03）：机器 → node 实例 → 管线 / 引擎快照 → 模型与服务 → 集群 / 参数。
# 列表级只回摘要（计数与标识），详情级才回快照三段 JSON，避免 5s 轮询放大流量。
@router.get("/relation")
def list_machine_relations(
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:query")),
):
    from app.services import machine_relation_service  # noqa: PLC0415

    return ok(machine_relation_service.list_relation_summaries(db))


@router.get("/{machine_id}/relation")
def get_machine_relation(
    machine_id: str,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:query")),
    all_params: bool = False,
):
    from app.services import machine_relation_service  # noqa: PLC0415

    try:
        return ok(
            machine_relation_service.build_relation_detail(
                db, machine_id, include_all_params=all_params
            )
        )
    except KeyError:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404) from None


@router.get("")
def list_bas_machines(
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:query")),
    cluster: str | None = None,
    page: int = 1,
    page_size: int = 0,
):
    machines, total = bas_machine_service.list_bas_machines(db, cluster, page, page_size)
    # 路由层只在响应里重复 clamp（与 service 同逻辑，保证返回一致）
    p = 1 if page < 1 else page
    ps = 0 if page_size < 0 else min(page_size, 100)
    return ok({
        "machines": [m.model_dump() for m in machines],
        "total": total,
        "page": p,
        "page_size": ps,
    })


@router.get("/{machine_id}")
def get_bas_machine(
    machine_id: str,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:query")),
):
    try:
        return ok(bas_machine_service.get_bas_machine(db, machine_id).model_dump())
    except KeyError:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404) from None


@router.post("")
def create_bas_machine(
    payload: BasMachineCreate,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:create")),
):
    """建档并签发一次性注册码；明文仅此一次（M3）。"""
    try:
        machine, register_code = bas_machine_service.create_bas_machine(db, payload, actor=user.username)
    except ValueError:
        raise ApiError("conflict", f"machine {payload.machineId} is already registered", 409) from None
    return ok({"machine": machine.model_dump(), "registerCode": register_code})


@router.put("/{machine_id}")
def update_bas_machine(
    machine_id: str,
    payload: BasMachineUpdate,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:update")),
):
    try:
        machine = bas_machine_service.update_bas_machine(db, machine_id, payload, actor=user.username)
    except KeyError:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404) from None
    return ok(machine.model_dump())


@router.delete("/{machine_id}", status_code=204)
def delete_bas_machine(
    machine_id: str,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:delete")),
):
    try:
        bas_machine_service.delete_bas_machine(db, machine_id, actor=user.username)
    except KeyError:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404) from None


@router.get("/{machine_id}/workloads")
def list_ops_workloads(
    machine_id: str,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:query")),
):
    try:
        detail = bas_machine_service.get_bas_machine(db, machine_id)
    except KeyError:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404) from None
    return ok({"workloads": [w.model_dump() for w in detail.workloads]})


@router.put("/{machine_id}/workloads")
def replace_ops_workloads(
    machine_id: str,
    payload: BasWorkloadsPut,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:update")),
):
    """M7：负载清单全量覆盖。"""
    try:
        workloads = bas_machine_service.upsert_ops_workloads(db, machine_id, payload.workloads, actor=user.username)
    except KeyError:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404) from None
    return ok({"workloads": [w.model_dump() for w in workloads]})


@router.get("/{machine_id}/config")
def config_view(
    machine_id: str,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:query")),
):
    """D1：机器参数视图（expected/actual/drift/source/...，Review Focus #5）。"""
    try:
        return ok({"rows": cfg_machine_config_service.config_view(db, machine_id)})
    except KeyError:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404) from None


@router.get("/{machine_id}/drift")
def drift_view(
    machine_id: str,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:query")),
):
    """D2：漂移摘要（agent 未回报的键未知、不算漂移）。"""
    try:
        return ok(cfg_machine_config_service.drift(db, machine_id))
    except KeyError:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404) from None


@router.get("/{machine_id}/draft")
def get_draft(
    machine_id: str,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:query")),
):
    """D3：机器草稿（values + version，version 供乐观锁）。"""
    return ok(cfg_machine_config_service.get_draft(db, machine_id))


@router.get("/{machine_id}/draft/render-check")
def render_check_draft(
    machine_id: str,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:query")),
):
    """P0-b：草稿渲染预检（不落库、不递增版本）；返回 valid + refused 键清单。"""
    try:
        return ok(agent_config_service.preview_render(db, machine_id))
    except KeyError:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404) from None


@router.put("/{machine_id}/draft")
def put_draft(
    machine_id: str,
    payload: BasMachineDraftPut,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:update")),
):
    """D4：保存草稿；非法值 400、base_version 过期 409。"""
    try:
        return ok(
            cfg_machine_config_service.put_draft(
                db, machine_id, payload.patch, base_version=payload.base_version, actor=user.username
            )
        )
    except KeyError:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404) from None


@router.delete("/{machine_id}/draft")
def clear_draft(
    machine_id: str,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:update")),
):
    """D5：清除草稿。"""
    cfg_machine_config_service.clear_draft(db, machine_id, actor=user.username)
    return ok({"cleared": True})


@router.post("/{machine_id}/draft/remove-keys")
def remove_draft_keys(
    machine_id: str,
    payload: BasMachineDraftRemoveKeys,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:update")),
):
    """P0-b：批量删除草稿键（一键移除预检 refused 的不兼容键）；base_version 乐观锁。"""
    try:
        return ok(
            cfg_machine_config_service.delete_draft_keys(
                db,
                machine_id,
                payload.keys,
                base_version=payload.base_version,
                actor=user.username,
            )
        )
    except KeyError:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404) from None


@router.post("/{machine_id}/deploy")
def deploy_config(
    machine_id: str,
    payload: BasMachineDeployIn,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:update")),
):
    """D6：push（期望+草稿）/ rollback（最近 ack 成功快照）；非 canary 需确认词。"""
    try:
        return ok(
            cfg_machine_config_service.deploy(
                db,
                machine_id,
                payload.rows,
                payload.mode,
                actor=user.username,
                confirm_word=payload.confirm_word,
            )
        )
    except KeyError:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404) from None


@router.post("/{machine_id}/commands")
def issue_command(
    machine_id: str,
    payload: OpsMachineCommandIn,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:operate")),
):
    """下发命令到 agent 队列；同机同类型已有未完成任务 → 409。"""
    try:
        command_payload = (
            {"service_id": payload.serviceId}
            if payload.kind == "health_check"
            else dict(payload.payload or {})
        )
        command = machine_command_service.issue(
            db,
            machine_id,
            payload.kind,
            actor=user.username,
            payload=command_payload,
        )
    except KeyError:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404) from None
    except ValueError as exc:
        if "in_flight" in str(exc):
            raise ApiError("command_in_flight", str(exc), 409) from None
        raise ApiError("unsupported_command", str(exc), 400) from None
    return ok(_command_out(command))


@router.get("/{machine_id}/commands")
def list_commands(
    machine_id: str,
    db: DbSession,
    limit: int = 20,
    user: CurrentUser = Depends(require_permission("console:machine:query")),
):
    """命令状态回显；limit 由路由限幅，防止一次拉全表。"""
    if BasMachineRepository(db).get(machine_id) is None:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404)
    return ok(
        [
            _command_out(row)
            for row in machine_command_service.list_for_machine(db, machine_id, limit=min(max(limit, 1), 100))
        ]
    )


@router.post("/register-test")
def register_test(
    payload: BasRegisterTestIn,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:create")),
):
    """M8：三步注册测试（simulate=fail 演练"agent 不来"）。"""
    return ok(bas_machine_service.register_test(db, payload, actor=user.username))


@router.post("/{machine_id}/test")
async def test_machine(
    machine_id: str,
    payload: BasMachineTestIn,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:operate")),
):
    """一次点击：注册态 + agent 诊断（连通性/模型参数/资源/日志）+ 复用现有表落库。"""
    if BasMachineRepository(db).get(machine_id) is None:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404)
    return ok(
        await bas_machine_test_service.run_test(
            db,
            machine_id,
            actor=user.username,
            simulate=payload.simulate,
            timeout_s=payload.timeoutMs / 1000,
        )
    )


@router.post("/auto-register")
def auto_register(
    payload: BasAutoRegisterIn,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:create")),
):
    """M9：自动注册受理（生成注册码挂待接入，不代 agent 完成注册）。"""
    try:
        return ok(bas_machine_service.auto_register(db, payload, actor=user.username))
    except ValueError:
        raise ApiError("conflict", f"machine {payload.machineId} is already registered", 409) from None


@router.post("/{machine_id}/pipelines/{instance_id}/pull")
async def pull_pipeline(
    machine_id: str,
    instance_id: str,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:operate")),
):
    """Task 2: 经 agent `machine_diagnose` 命令拉取该机器上指定 pipeline 实例的全量信息。

    agent 采集为机器级，UI 端如实标注为「本机部署快照」，不伪造实例级归属。
    机器不存在 → 404；实例未绑定该机器 → 404（不泄露其它机器数据）；
    命令通道/命令下发有终态回执 → 200 聚合；回执超时 → 200 degraded=true。
    """
    repo = BasMachineRepository(db)
    if repo.get(machine_id) is None:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404)
    inst = db.scalar(select(BasInstance).where(BasInstance.instance_id == instance_id))
    if inst is None or inst.machine_id != machine_id:
        raise ApiError(
            "instance_not_bound_to_machine",
            f"instance {instance_id} is not bound to machine {machine_id}",
            404,
        )

    try:
        command = machine_command_service.issue(
            db, machine_id, "machine_diagnose", actor=user.username, ttl_s=45
        )
    except ValueError as exc:
        if "in_flight" in str(exc):
            raise ApiError("command_in_flight", str(exc), 409) from None
        raise ApiError("unsupported_command", str(exc), 400) from None
    except KeyError:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404) from None

    report = await command_waiter.command_waiter.wait(command["command_id"], timeout_s=30)

    snap_row = db.scalar(select(OpsEngineSnapshot).where(OpsEngineSnapshot.machine_id == machine_id))
    snapshot = None
    if snap_row is not None:
        snapshot = {
            "pipeline_version": snap_row.pipeline_version,
            "digest": snap_row.digest,
            "generated_at": snap_row.generated_at or None,
            "state": snap_row.state,
        }

    degraded = False
    reason = None
    if report is None:
        degraded = True
        reason = "agent_timeout"
        result = None
    else:
        if not report.get("ok", True):
            degraded = True
        result = report

    return ok({
        "ok": True,
        "degraded": degraded,
        "reason": reason,
        "result": result,
        "snapshot": snapshot,
        "command_id": command["command_id"],
    })


@router.post("/{machine_id}/agent-sync")
def agent_sync(
    machine_id: str,
    db: DbSession,
    timeoutSec: int = 30,
    user: CurrentUser = Depends(require_permission("console:machine:operate")),
):
    """Deploy 页 Agent 同步：拉取本机 pipeline/模型/服务/参数关联并落库快照。

    机器不存在 → 404；无 operate 权限 → 403；同步结果落 deploy_agent_sync_run 并返回。
    """
    if BasMachineRepository(db).get(machine_id) is None:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404)
    try:
        run = deploy_agent_sync_service.run_agent_sync(
            db,
            machine_id,
            actor=user.username,
            role=user.role or "",
            timeout_s=float(timeoutSec),
        )
    except KeyError:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404) from None
    return ok(run)


@router.get("/{machine_id}/agent-sync/latest")
def get_agent_sync_latest(
    machine_id: str,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:query")),
):
    """最近一次 Agent 同步记录；无记录返回 data=null。"""
    if BasMachineRepository(db).get(machine_id) is None:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404)
    return ok(deploy_agent_sync_service.latest_run(db, machine_id))


@router.get("/{machine_id}/agent-sync/progress")
def get_agent_sync_progress(
    machine_id: str,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:machine:query")),
):
    """采集进度：当前/最近一次 agent-sync 的阶段、百分比与已采条目。

    进程内状态（单进程部署），服务重启后为空；无采集记录返回 data=null。
    """
    if BasMachineRepository(db).get(machine_id) is None:
        raise ApiError("not_found", f"machine {machine_id} does not exist", 404)
    return ok(deploy_agent_sync_service.progress_of(machine_id))
