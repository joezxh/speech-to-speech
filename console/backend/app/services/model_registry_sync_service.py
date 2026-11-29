"""多机模型上报合并与 agent 快照写回。

保守合并：只有上报成功的机器参与新增/移除/变更；冲突版本只报 drift，
绝不挑一台“赢”。管理字段 managed_* 永远由 console 独占。
"""

from __future__ import annotations

import asyncio
from typing import Any

from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.machine import ParamMachine
from app.models.service_registry import ParamModelDeployment, ParamServiceRegistry
from app.repositories import model_registry_repository as repo
from app.services import command_waiter, machine_command_service


def merge_from_reports(
    source: str, local: dict[str, dict], reports: list[dict]
) -> dict[str, Any]:
    """对本地快照与多机上报做纯函数分类，返回可审计的差异。"""
    ok_reports = [item for item in reports if item.get("ok")]
    observed: dict[str, set[str]] = {}
    for report in ok_reports:
        for card in report.get("cards") or []:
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
    cards = [item for item in (payload or {}).get("cards") or [] if isinstance(item, dict)]
    upserted: list[str] = []
    for card in cards:
        row = repo.upsert_card(db, card, source=f"agent:{machine_id}")
        upserted.append(row.model_id)
    for backend in (payload or {}).get("backends") or []:
        if isinstance(backend, dict):
            repo.upsert_backend(db, backend)
    db.commit()
    return {"machine_id": machine_id, "upserted": upserted}


def handle_agent_deployments(db: Session, machine_id: str, payload: dict) -> dict[str, Any]:
    from app.db.base import utcnow

    count = 0
    for raw in (payload or {}).get("deployments") or []:
        if not isinstance(raw, dict):
            continue
        service_id = str(raw.get("service_id") or raw.get("serviceId") or "")
        if not service_id:
            continue
        service = db.scalar(
            select(ParamServiceRegistry).where(ParamServiceRegistry.service_id == service_id)
        )
        if service is None:
            service = ParamServiceRegistry(service_id=service_id, machine_id=machine_id)
            db.add(service)
        service.machine_id = str(raw.get("machine_id") or machine_id)
        service.kind = str(raw.get("kind") or service.kind or "pipeline")
        service.engine = str(raw.get("engine") or service.engine or "")
        port = raw.get("port")
        if port is not None:
            service.port = int(port)
        service.endpoint = str(raw.get("endpoint") or service.endpoint or "")
        service.reg_info = dict(raw.get("reg_info") or service.reg_info or {})
        service.model_card_id = raw.get("model_card_id") or raw.get("modelCardId")

        deployment = db.scalar(
            select(ParamModelDeployment).where(
                ParamModelDeployment.machine_id == service.machine_id,
                ParamModelDeployment.model_card_id == service.model_card_id,
                ParamModelDeployment.service_id == service_id,
            )
        )
        if deployment is None:
            deployment = ParamModelDeployment(
                machine_id=service.machine_id,
                model_card_id=service.model_card_id or "",
                service_id=service_id,
            )
            db.add(deployment)
        if "startup_params" in raw:
            deployment.startup_params = dict(raw.get("startup_params") or {})
        deployment.agent_state = str(raw.get("agent_state") or deployment.agent_state)
        deployment.collected_at = utcnow()
        if raw.get("verified"):
            deployment.verified_at = utcnow()
        count += 1
    db.commit()
    return {"machine_id": machine_id, "upserted": count}


def sync_all(db: Session, *, timeout_s: float = 10.0) -> dict[str, Any]:
    """广播 refresh_model_cards，合并各机快照；单机失败不回滚其他机器。"""
    machines = list(db.scalars(select(ParamMachine)).all())
    local = {
        row.model_id: {"version": row.version}
        for row in repo.list_cards(db)
    }
    reports: list[dict] = []
    degraded: list[str] = []
    for machine in machines:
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
            reports.append({"machine_id": machine.machine_id, "ok": False, "cards": []})
        else:
            reports.append(
                {
                    "machine_id": machine.machine_id,
                    "ok": bool(report.get("ok")),
                    "cards": (report.get("result") or {}).get("cards", []),
                }
            )
    summary = merge_from_reports("console", local, reports)
    return {"ok": not degraded and not summary["drift"], "degraded": degraded, "summary": summary}
