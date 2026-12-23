"""Chain B: push a session patch to live connections, touching no files (A.9).

The console does not re-implement `handle_session_update`: it trims the payload
against A.9's whitelist and forwards it, so language checks and
`invalid_session_type` stay in exactly one place (spec §3.2.3).
"""

from __future__ import annotations

import asyncio
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.bas_instance import BasInstance
from app.models.sess_record import SessRecord
from app.repositories.ops_audit_repository import OpsAuditRepository
from app.services import command_waiter, machine_command_service
from app.services.param_effect_keys import HOT_PARAM_KEYS

TIMEOUT_S = 10.0
SCOPES = frozenset({"all", "pipeline", "session"})
HINT = (
    "只影响当前活跃连接；空闲 unit 与新连接仍读 init_chat_prompt，"
    "改默认人设需要同时发布配置并重启 pipeline。"
)

# A.9's whitelist as a tree; `None` means “this whole node is allowed”.
# `audio.input.turn_detection` is a leaf on purpose: A.9 whitelists the object,
# and which of its keys actually change behaviour (§2.2) is the pipeline's call.
WHITELIST: dict[str, Any] = {
    "instructions": None,
    "extensions": None,
    "audio": {"input": {"turn_detection": None, "transcription": {"language": None}}},
}


def prune(session: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Keep A.9's four paths and name everything else."""
    clean: dict[str, Any] = {}
    rejected: list[str] = []
    _walk(session, WHITELIST, "", clean, rejected)
    return clean, rejected


def hot_whitelisted(path: str) -> bool:
    """True when `path` survives A.9's whitelist.

    Same tree as `prune`, but answering for one dotted path instead of a
    payload: the front-office settings page needs to know which fields it
    may push to live sessions before it offers to push them.
    """
    node: Any = WHITELIST
    for part in path.split("."):
        if node is None:
            return True
        if isinstance(node, dict) and part in node:
            node = node[part]
        else:
            return False
    return node is None


def _walk(
    node: Any, tree: dict[str, Any], prefix: str, out: dict[str, Any], rejected: list[str]
) -> None:
    if not isinstance(node, dict):
        rejected.append(prefix or "<root>")
        return
    for key, value in node.items():
        path = f"{prefix}.{key}" if prefix else key
        if key not in tree:
            # Name the leaves, not the branch: “audio.output” tells an operator
            # nothing about which field to remove, and the branch may hold several.
            if isinstance(value, dict):
                rejected.extend(_paths(value, path) or [path])
            else:
                rejected.append(path)
            continue
        branch = tree[key]
        if branch is None:
            out[key] = value
            continue
        if not isinstance(value, dict):
            rejected.append(path)
            continue
        child: dict[str, Any] = {}
        _walk(value, branch, path, child, rejected)
        if child:
            out[key] = child


def _paths(node: dict[str, Any], prefix: str = "") -> list[str]:
    """Dotted leaf names for the audit row: names only, never values (§10.1)."""
    out: list[str] = []
    for key, value in node.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            out.extend(_paths(value, path) or [path])
        else:
            out.append(path)
    return out


def update(
    db,
    profile: str,
    *,
    scope: str,
    target: Any,
    session: dict[str, Any],
    actor: str,
    role: str,
    request_id: str = "",
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Trim, forward, audit. Partial failure is normal (A.9: idempotent overwrite).

    ``params``（可选）为参数级热更：catalog 键 → 值（如 ``blocks.vad.settings.thresh``），
    白名单 = HOT_PARAM_KEYS（catalog v3 生成物）。session 与 params 可同传。
    """
    if scope not in SCOPES:
        raise ApiError("invalid_parameter", f"unknown scope {scope!r}", 400)
    if scope == "pipeline" and not isinstance(target, int):
        raise ApiError("invalid_parameter", "scope=pipeline needs an integer target", 400)
    if scope == "session" and not isinstance(target, str):
        raise ApiError("invalid_parameter", "scope=session needs a session id", 400)
    if scope == "all" and target is not None:
        raise ApiError("invalid_parameter", "scope=all takes no target", 400)

    clean_params: dict[str, Any] = {}
    if params:
        unknown = sorted(set(params) - HOT_PARAM_KEYS)
        if unknown:
            raise ApiError(
                "unsupported_field",
                "these params cannot be hot-updated on a live pipeline",
                400,
                detail=[{"field": key} for key in unknown],
            )
        clean_params = dict(params)

    clean, rejected = prune(session)
    if rejected:
        raise ApiError(
            "unsupported_field",
            "these fields cannot be changed on a live session",
            400,
            detail=[{"field": path} for path in rejected],
        )
    if not clean and not clean_params:
        raise ApiError("invalid_parameter", "the session patch is empty", 400)

    fields = sorted({*_paths(clean), *clean_params})
    try:
        body = _forward(db, scope, target, clean, clean_params or None)
    except ApiError as exc:
        _audit(db, profile, actor, role, request_id, fields, "failed", exc.code)
        raise

    audit = _audit(db, profile, actor, role, request_id, fields, "ok", None)
    result = {
        "updated": [str(item) for item in body.get("updated") or []],
        "failed": [
            item if isinstance(item, dict) and "reason" in item
            else {"sessionId": str(item.get("session_id", "")), "error": str(item.get("error", ""))}
            for item in body.get("failed") or []
            if isinstance(item, dict)
        ],
        "perMachine": body.get("perMachine") or [],
        "auditId": str(audit.id),
        "hint": HINT,
    }
    if body.get("_http_status"):
        result["_http_status"] = body["_http_status"]
    return result


def _target_machines(db: Session, scope: str, target: Any) -> list[str]:
    """scope→机器：all 广播全部已绑定实例；pipeline 按 unit；session 按会话记录。"""
    rows = list(db.scalars(select(BasInstance)).all())
    if scope == "all":
        return sorted({row.machine_id for row in rows if row.machine_id})
    if scope == "pipeline":
        matched = [
            row for row in rows
            if row.machine_id and str((row.labels_json or {}).get("unit")) == str(target)
        ]
        return sorted({row.machine_id for row in matched})
    record = db.scalar(
        select(SessRecord).where(SessRecord.pipeline_session_id == str(target))
    )
    if record is None or not record.instance_id:
        return []
    row = next((row for row in rows if row.instance_id == record.instance_id), None)
    return [row.machine_id] if row and row.machine_id else []


def _forward(
    db: Session,
    scope: str,
    target: Any,
    session: dict[str, Any],
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """console 不再直连 pipeline：每条已绑定机器下发 sessions_update 命令并等回执。

    ``params`` 非空时一并放入命令 payload，agent 侧分两通道
    （config/patch + sessions/update）执行并回执 updated/failed。
    """
    machines = _target_machines(db, scope, target)
    if not machines:
        raise ApiError("instance_not_registered", "no bound machine for this target", 400)

    payload_extra: dict[str, Any] = {}
    if params:
        payload_extra["params"] = params
    bodies: list[dict[str, Any]] = []
    per_machine: list[dict[str, Any]] = []
    for machine_id in machines:
        try:
            command = machine_command_service.issue(
                db,
                machine_id,
                "sessions_update",
                actor="session-hot-update",
                payload={"scope": scope, "target": target, "session": session, **payload_extra},
            )
            report = asyncio.run(command_waiter.command_waiter.wait(command["command_id"], TIMEOUT_S))
        except (KeyError, ValueError) as exc:
            report = None
            error = str(exc)
        else:
            error = str(report.get("error") or "") if report and not report.get("ok") else ""
        if report is None:
            per_machine.append({"machineId": machine_id, "ok": False, "error": error or "agent_timeout"})
            continue
        body = dict(report.get("result") or {})
        bodies.append(body)
        per_machine.append(
            {"machineId": machine_id, "ok": bool(report.get("ok")), "error": error}
        )

    reachable = [item for item in per_machine if item["ok"]]
    if not reachable:
        raise ApiError("agent_unreachable", "no agent acknowledged the update", 502)

    updated = sorted({str(item) for body in bodies for item in body.get("updated") or []})
    failed = [dict(item) for body in bodies for item in body.get("failed") or []]
    result: dict[str, Any] = {"updated": updated, "failed": failed, "perMachine": per_machine}
    if len(reachable) != len(per_machine):
        result["_http_status"] = 207
    return result


def _audit(db, profile, actor, role, request_id, fields, result, error_code):
    return OpsAuditRepository(db).record(
        actor=actor,
        role=role,
        action="session.update",
        profile=profile,
        fields=fields,
        result=result,
        error_code=error_code,
        request_id=request_id,
    )
