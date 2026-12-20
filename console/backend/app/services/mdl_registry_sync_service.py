"""多机模型上报合并与 agent 快照写回。

保守合并：只有上报成功的机器参与新增/移除/变更；冲突版本只报 drift，
绝不挑一台“赢”。管理字段 managed_* 永远由 console 独占。
"""

from __future__ import annotations

import asyncio
from typing import Any

from loguru import logger
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models.bas_machine import BasMachine
from app.models.mdl_registry import MdlCard
from app.models.mdl_service import MdlDeployment, MdlService
from app.repositories import mdl_registry_repository as repo
from app.services import command_waiter, machine_command_service

#: agent 上报不允许覆盖的人工/种子维护的 reg_info 顶层元数据键；
#: 仅当现值为空时用上报值补空，原始上报整体保留在 agentSnapshot。
PROTECTED_REG_INFO_KEYS = ("group", "description", "method", "backendKey", "settings")

#: 已废弃的 reg_info 键：迁移清洗存量，同步链路也不允许重新写入。
DEPRECATED_REG_INFO_KEYS = ("probeKey", "vramGb")


def _merge_agent_reg_info(existing: Any, incoming: Any) -> dict[str, Any]:
    """合并 agent reg_info 快照。

    - 废弃键（probeKey/vramGb）一律丢弃；
    - 受保护的人工元数据（group/description/method/backendKey/settings）
      已有非空值时不覆盖，只补空；
    - 其余 agent 拥有的运行时键用上报值覆盖（未上报的旧键保留）；
    - 原始上报（清洗废弃键后）整体存入 ``agentSnapshot``。
    """

    current = dict(existing or {})
    reported = dict(incoming or {})

    snapshot = dict(current.get("agentSnapshot") or {})
    snapshot.update(
        {k: v for k, v in reported.items() if k not in DEPRECATED_REG_INFO_KEYS}
    )

    merged = {
        k: v
        for k, v in current.items()
        if k != "agentSnapshot" and k not in DEPRECATED_REG_INFO_KEYS
    }
    for key, value in reported.items():
        if key in DEPRECATED_REG_INFO_KEYS:
            continue
        if key in PROTECTED_REG_INFO_KEYS:
            if not merged.get(key):
                merged[key] = value
        else:
            merged[key] = value
    if snapshot:
        merged["agentSnapshot"] = snapshot
    return merged


def _valid_port(value: Any) -> int | None:
    try:
        port = int(value)
    except (TypeError, ValueError):
        return None
    return port if 1 <= port <= 65535 else None


def _resolve_model_ref(
    db: Session, raw_card: str, raw_name: str
) -> tuple[str | None, str]:
    """把上报的模型标识解析为 (已知卡片 FK, 原始模型字符串)。

    未知模型字符串不写 FK（由调用方把 model_card_id 置空），但保留在
    ``model_name`` 供 UI 展示与后续卡片补齐后重新关联。
    """

    card_ref = (raw_card or "").strip()
    name_ref = (raw_name or "").strip()
    for candidate in (card_ref, name_ref):
        if candidate and db.scalar(
            select(MdlCard.model_id).where(MdlCard.model_id == candidate)
        ):
            return candidate, (name_ref or card_ref or candidate)[:512]
    return None, (name_ref or card_ref)[:512]


def _find_agent_service(
    db: Session, *, machine_id: str, local_id: str, service_key: str
) -> MdlService | None:
    """按 (machine_id, service_key/本地 service_id) 幂等查找服务。

    避免只按全局 service_id 匹配造成的跨机器碰撞；兼容历史 machine_id 为空
    或 service_key 尚未回填的行。
    """

    within_machine = db.scalar(
        select(MdlService)
        .where(
            MdlService.machine_id == machine_id,
            or_(
                MdlService.service_key == service_key,
                MdlService.service_key == local_id,
                MdlService.service_id == local_id,
                MdlService.service_id == service_key,
            ),
        )
        .order_by(MdlService.id.asc())
    )
    if within_machine is not None:
        return within_machine
    # 历史行：全局 service_id 命中且未绑定/就属于本机时可接管。
    return db.scalar(
        select(MdlService)
        .where(
            MdlService.service_id == local_id,
            or_(MdlService.machine_id.is_(None), MdlService.machine_id == machine_id),
        )
        .order_by(MdlService.id.asc())
    )


def _global_service_id(db: Session, *, machine_id: str, local_id: str) -> str:
    """生成不与其他机器碰撞的全局 service_id（local_id 本身空闲则原样使用）。"""

    if db.scalar(select(MdlService.id).where(MdlService.service_id == local_id)) is None:
        return local_id
    base = f"{machine_id}:{local_id}"[:110]
    candidate = base
    suffix = 1
    while db.scalar(select(MdlService.id).where(MdlService.service_id == candidate)):
        candidate = f"{base}-{suffix}"[:128]
        suffix += 1
    return candidate



def _dict_list(value: Any) -> list[dict]:
    """容忍 agent 把数量（int）当结果字段上报，避免误当成可迭代对象。"""
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _row_snapshot(row: Any) -> dict[str, Any]:
    """把 ORM 行转成可安全序列化、且不受后续 commit 过期影响的快照。"""
    stamp = getattr(row, "synced_at", None)
    return {
        "modelId": row.model_id,
        "name": row.name,
        "version": row.version,
        "kind": row.kind,
        "kinds": list(row.kinds or ([row.kind] if row.kind else [])),
        "source": row.source,
        "syncedAt": stamp.isoformat() if stamp else None,
    }


def merge_from_reports(
    source: str, local: dict[str, dict], reports: list[dict]
) -> dict[str, Any]:
    """对本地快照与多机上报做纯函数分类，返回可审计的差异。"""
    ok_reports = [item for item in reports if item.get("ok")]
    observed: dict[str, set[str]] = {}
    for report in ok_reports:
        for card in _dict_list(report.get("cards")):
            model_id = str(card.get("id") or card.get("modelId") or "")
            if model_id:
                observed.setdefault(model_id, set()).add(str(card.get("version") or ""))
    ids = set(observed)
    added = sorted(ids - set(local))
    removed = sorted(set(local) - ids)
    drift = [
        {"model_id": model_id, "versions": sorted(versions)}
        for model_id, versions in sorted(observed.items())
        if len(versions) > 1
    ]
    changed = sorted(
        model_id
        for model_id, versions in observed.items()
        if len(versions) == 1 and model_id in local
        and next(iter(versions)) != str(local[model_id].get("version") or "")
    )
    return {
        "source": source,
        "added": added,
        "removed": removed,
        "changed": changed,
        "drift": drift,
        "ok_machines": [str(item.get("machine_id") or "") for item in ok_reports],
    }


def handle_agent_cards(db: Session, machine_id: str, payload: dict) -> dict[str, Any]:
    body = payload if isinstance(payload, dict) else {}
    cards = _dict_list(body.get("cards"))
    upserted: list[str] = []
    provider_names = repo.provider_lookup(db) if cards else {}
    for card in cards:
        row = repo.upsert_card(
            db, card, source=f"agent:{machine_id}", provider_names=provider_names
        )
        upserted.append(row.model_id)
    backends_upserted: list[str] = []
    for backend in _dict_list(body.get("backends")):
        row = repo.upsert_backend(db, backend)
        backends_upserted.append(row.backend_name)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {
        "machine_id": machine_id,
        "upserted": upserted,
        "backends_upserted": backends_upserted,
    }


def handle_agent_deployments(db: Session, machine_id: str, payload: dict) -> dict[str, Any]:
    count = 0
    for raw in _dict_list((payload if isinstance(payload, dict) else {}).get("deployments")):
        if not isinstance(raw, dict):
            continue
        local_id = str(raw.get("service_id") or raw.get("serviceId") or "").strip()
        if not local_id:
            continue
        effective_machine = str(raw.get("machine_id") or machine_id or "").strip()
        if not effective_machine:
            # mdl_deployment.machine_id 为 NOT NULL，缺机器的上报无法落库。
            continue
        service_key = str(
            raw.get("service_key") or raw.get("serviceKey") or local_id
        ).strip() or local_id

        service = _find_agent_service(
            db,
            machine_id=effective_machine,
            local_id=local_id,
            service_key=service_key,
        )
        if service is None:
            # 全局 service_id 可能被另一台机器的同名本地服务占用，
            # 碰撞时用 machine:local 派生命名空间，保证 (机器, 本地键) 幂等。
            global_id = _global_service_id(
                db, machine_id=effective_machine, local_id=local_id
            )
            service = MdlService(
                service_id=global_id,
                service_key=service_key,
                source="agent",
                machine_id=effective_machine,
                kind=str(raw.get("kind") or "pipeline"),
                engine=str(raw.get("engine") or ""),
            )
            db.add(service)
            db.flush()
        else:
            # 历史未绑定机器的行在首次收到本机上报时接管。
            if not service.machine_id:
                service.machine_id = effective_machine

        if raw.get("kind"):
            service.kind = str(raw.get("kind"))
        if raw.get("engine") is not None:
            service.engine = str(raw.get("engine") or "")
        port = _valid_port(raw.get("port"))
        if port is not None:
            service.port = port
        raw_endpoint = str(raw.get("endpoint") or "")
        if raw_endpoint and not service.endpoint:
            # 人工/种子已填写的非空 endpoint 不被 agent 覆盖，只补空。
            service.endpoint = raw_endpoint
        if "reg_info" in raw or "regInfo" in raw:
            incoming_reg = raw.get("reg_info")
            if incoming_reg is None:
                incoming_reg = raw.get("regInfo")
            service.reg_info = _merge_agent_reg_info(service.reg_info, incoming_reg)

        # 部署关系按 (machine_id, service_id) upsert；模型是 deployment 的属性。
        deployment = db.scalar(
            select(MdlDeployment).where(
                MdlDeployment.machine_id == effective_machine,
                MdlDeployment.service_id == service.service_id,
            )
        )
        if deployment is None:
            deployment = MdlDeployment(
                machine_id=effective_machine,
                service_id=service.service_id,
                model_card_id=None,
                model_name="",
            )
            db.add(deployment)

        has_model_ref = any(
            key in raw for key in ("model_card_id", "modelCardId", "model_name", "modelName")
        )
        if has_model_ref:
            card_id, model_name = _resolve_model_ref(
                db,
                str(raw.get("model_card_id") or raw.get("modelCardId") or ""),
                str(raw.get("model_name") or raw.get("modelName") or ""),
            )
            deployment.model_card_id = card_id
            deployment.model_name = model_name

        if "startup_params" in raw:
            deployment.startup_params = dict(raw.get("startup_params") or {})
        if raw.get("agent_state"):
            deployment.agent_state = str(raw.get("agent_state"))
        deployment.collected_at = utcnow()
        if raw.get("verified"):
            deployment.verified_at = utcnow()
        count += 1
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"machine_id": machine_id, "upserted": count}


def sync_all(
    db: Session, *, timeout_s: float = 25.0, machine_ids: list[str] | None = None
) -> dict[str, Any]:
    """采集模型卡片：可限定机器，按 model_id 幂等覆盖，单机失败降级。"""
    machines = list(db.scalars(select(BasMachine)).all())
    scoped = bool(machine_ids)
    missing: list[str] = []
    if scoped:
        wanted = set(machine_ids or [])
        machines = [machine for machine in machines if machine.machine_id in wanted]
        missing = sorted(wanted - {machine.machine_id for machine in machines})
    started_at = utcnow()
    before_rows = {row.model_id: _row_snapshot(row) for row in repo.list_cards(db)}
    local = {key: {"version": row["version"]} for key, row in before_rows.items()}
    reports: list[dict] = []
    degraded: list[str] = list(missing)
    for machine in machines:
        reported_at = utcnow().isoformat()
        cards_reported = 0
        backends_reported = 0
        try:
            command = machine_command_service.issue(
                db, machine.machine_id, "refresh_model_cards", actor="system-sync"
            )
            report = asyncio.run(command_waiter.command_waiter.wait(command["command_id"], timeout_s))
        except (KeyError, ValueError) as exc:
            report = None
            logger.warning("model card sync skipped on {}: {}", machine.machine_id, exc)
        if report is None:
            degraded.append(machine.machine_id)
            reports.append({
                "machine_id": machine.machine_id, "ok": False,
                "cards": [], "cards_reported": 0,
                "backends_reported": 0, "reported_at": reported_at,
            })
        else:
            result = report.get("result")
            result = result if isinstance(result, dict) else {}
            cards = _dict_list(result.get("cards"))
            raw_count = result.get("cards")
            cards_reported = raw_count if isinstance(raw_count, int) else len(cards)
            raw_backends = result.get("backends")
            backends_reported = raw_backends if isinstance(raw_backends, int) else 0
            # 真实 agent 的 refresh_model_cards 回执只有数量：卡片/后端已由
            # POST /agent/model-cards 直接落库；列表型回执仅用于兼容旧调用方。
            if report.get("ok") and cards:
                handle_agent_cards(db, machine.machine_id, result)
            if not report.get("ok"):
                degraded.append(machine.machine_id)
            reports.append({
                "machine_id": machine.machine_id,
                "ok": bool(report.get("ok")),
                "cards": cards,
                "cards_reported": cards_reported,
                "backends_reported": backends_reported,
                "reported_at": reported_at,
            })
    after_rows = {row.model_id: _row_snapshot(row) for row in repo.list_cards(db)}
    summary = merge_from_reports("console", local, reports)
    # 差异以数据库最终快照为准，兼容「agent 直接上报、回执只带数量」的路径。
    added = sorted(set(after_rows) - set(before_rows))
    changed = sorted(
        model_id for model_id in set(after_rows) & set(before_rows)
        if after_rows[model_id]["version"] != before_rows[model_id]["version"]
    )
    summary["added"] = added
    summary["changed"] = changed
    # 子集采集不能以未上报的机器为依据判定模型被移除。
    removed = [] if scoped else sorted(set(before_rows) - set(after_rows))
    summary["removed"] = removed

    details: list[dict[str, Any]] = []
    for model_id in added:
        details.append({"action": "added", **after_rows[model_id]})
    for model_id in changed:
        details.append({"action": "changed", **after_rows[model_id]})
    for model_id in removed:
        details.append({"action": "removed", **before_rows[model_id]})
    for item in summary["drift"]:
        snapshot = after_rows.get(item["model_id"]) or before_rows.get(item["model_id"]) or {}
        details.append({"action": "drift", **snapshot, "versions": item["versions"]})

    machines_out = [
        {
            "machineId": item["machine_id"],
            "state": "ok" if item["ok"] else "degraded",
            "cards": item["cards_reported"],
            "backends": item["backends_reported"],
            "reportedAt": item["reported_at"],
            "error": "" if item["ok"] else "agent did not report in time",
        }
        for item in reports
    ] + [
        {"machineId": machine_id, "state": "degraded", "cards": 0, "backends": 0,
         "reportedAt": started_at.isoformat(), "error": "machine not found"}
        for machine_id in missing
    ]
    ok = not degraded and not summary["drift"]
    status = "ok" if ok else ("failed" if not [m for m in machines_out if m["state"] == "ok"] else "partial")
    return {
        "ok": ok,
        "status": status,
        "scope": "agents" if scoped else "all",
        "startedAt": started_at.isoformat(),
        "finishedAt": utcnow().isoformat(),
        "degraded": degraded,
        "summary": summary,
        "total": len(after_rows),
        "changedTotal": len(details),
        "details": details,
        "machines": machines_out,
    }