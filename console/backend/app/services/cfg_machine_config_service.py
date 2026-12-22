"""机器参数面 D1/D2（Task 20，spec 2026-11-17 §7.2.4）。

期望值唯一真源 = profile live 渲染值；未覆盖回落 catalog 默认；未回报的键
actual=None、drift=False（"未知"不是漂移，Review Focus #5）。
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.exposure import MASK, mask, mask_value
from app.db.base import utcnow
from app.models.ops_audit import OpsAudit
from app.schemas.common import json_safe

from app.models.cfg_machine_config import CfgAgentConfigVersion, CfgMachineValue, CfgMachineDraft
from app.repositories.bas_machine_repository import BasMachineRepository
from app.services import agent_config_service, layout_service as layout
from app.services import publish_flow_service
from app.services.cfg_param_scope import resolve_scope

SOURCE_PROFILE = "profile"
SOURCE_DEFAULT = "期望默认"


def _catalog_entry(key: str):
    return publish_flow_service.entries().get(key)


def _machine_profile(db: Session, machine_id: str) -> str:
    machine = BasMachineRepository(db).get(machine_id)
    if machine is None:
        raise KeyError(machine_id)
    # 与管线关联同口径：机器 profile → 集群基线 → prod（spec §7.2.3 D1）。
    return agent_config_service.resolve_machine_profile(db, machine)


def _locate_in(base: dict | None, profile: str, entry) -> str | None:
    """在已加载的 profile 文档里定位一个目录键；定位不到或读不出返回 None。"""
    if base is None:
        return None
    located, _reason = layout.locate(base, profile, entry)
    if located is None:
        return None
    node: object = base
    try:
        for part in located:
            node = node[part]  # type: ignore[index]
    except (KeyError, IndexError, TypeError):
        return None
    return str(node)


def _locate_live(profile: str, key: str) -> str | None:
    entry = _catalog_entry(key)
    if entry is None:
        return None
    base = publish_flow_service.require_profile(profile)
    return _locate_in(base, profile, entry)


def expected_map(db: Session, profile: str) -> dict[str, tuple[str | None, str]]:
    """一次读基底文档定位全部目录键的期望值：key → (值, 基线来源)。

    列表级聚合按 profile 缓存本结果：逐键定位是纯内存操作，而重复读取
    基底文档会把一次列表请求放大成 N 台机器 × N 个参数的库读。
    """
    entries = publish_flow_service.entries()
    try:
        base = publish_flow_service.require_profile(profile)
    except ApiError:
        base = None
    out: dict[str, tuple[str | None, str]] = {}
    for key, entry in entries.items():
        live = _locate_in(base, profile, entry)
        if live is not None:
            out[key] = (live, SOURCE_PROFILE)
            continue
        if entry.default is not None:
            out[key] = (str(entry.default), SOURCE_DEFAULT)
            continue
        from app.services import cfg_param_schema_service  # noqa: PLC0415 - 避免环

        default = cfg_param_schema_service.default_for_key(db, key)
        out[key] = (None if default is None else str(default), SOURCE_DEFAULT)
    return out


def expected_value(db: Session, machine_id: str, key: str) -> tuple[str | None, str]:
    """(期望值, 基线来源)：profile live 渲染值优先，回落 catalog 默认。"""
    entry = _catalog_entry(key)
    profile = _machine_profile(db, machine_id)
    live = _locate_live(profile, key)
    if live is not None:
        return live, SOURCE_PROFILE
    if entry is not None and entry.default is not None:
        return str(entry.default), SOURCE_DEFAULT
    from app.services import cfg_param_schema_service# noqa: PLC0415 - 避免环

    default = cfg_param_schema_service.default_for_key(db, key)
    return (None if default is None else str(default)), SOURCE_DEFAULT


def config_view(db: Session, machine_id: str) -> list[dict]:
    """每目录行：expected/actual/drift/source/effect/exposure/risk/anchor + 目录元数据。

    元数据（default/what/type/choices/scope/impact/changeCost/sourceRef）来自
    catalog 条目，供部署页参数表与模板面板共用（原型 11 列的前 6 列取这里）。

    密钥类键的 expected/actual/draft 一律打码（`***`）——2026-12-17 起密钥参数
    也进 DB 并随下发通道写目标机 `.env`，读取面不能把真值回显到浏览器。drift
    仍按真值计算，只是不外泄。
    """
    reported = {
        row.param_key: row.actual_value
        for row in db.scalars(
            select(CfgMachineValue).where(CfgMachineValue.machine_id == machine_id)
        ).all()
    }
    draft = draft_values(db, machine_id)
    profile = _machine_profile(db, machine_id)
    # 一次读基底文档定位全部期望值（逐键定位是内存操作，读库才是贵的）。
    expected_all = expected_map(db, profile)
    rows: list[dict] = []
    for entry in publish_flow_service.entries().values():
        expected, source = expected_all.get(entry.key, (None, SOURCE_DEFAULT))
        actual = reported.get(entry.key)
        rows.append(
            {
                "key": entry.key,
                "stage": entry.stage,
                "backend": entry.backend,
                "expected": mask_value(entry.key, expected),
                "actual": mask_value(entry.key, actual),
                "drift": actual is not None and str(actual) != str(expected),
                "source": source,
                "effect": entry.effect,
                "exposure": entry.exposure,
                "risk": entry.risk,
                "anchor": entry.anchor,
                "default": json_safe(entry.default),
                "what": entry.what,
                "type": entry.type,
                "choices": list(entry.choices),
                "scope": resolve_scope(entry),
                "impact": entry.impact,
                "changeCost": entry.change_cost,
                "sourceRef": entry.source_ref,
                "draft": mask_value(entry.key, draft.get(entry.key)),
            }
        )
    return sorted(rows, key=lambda row: row["key"])


def draft_values(db: Session, machine_id: str) -> dict[str, str]:
    """机器草稿键值（模板"应用到草稿"与部署页草稿徽章共用）。"""
    return {
        row.param_key: row.value
        for row in db.scalars(
            select(CfgMachineDraft).where(CfgMachineDraft.machine_id == machine_id)
        ).all()
    }


def drift(db: Session, machine_id: str) -> dict:
    rows = config_view(db, machine_id)
    return {
        "drift_count": sum(1 for row in rows if row["drift"]),
        "rows": rows,
    }


# ---- D3–D5：机器级草稿（校验走 catalog 条目的 type/choices） ----------------


def _validate_patch(patch: dict[str, str]) -> None:
    entries = publish_flow_service.entries()
    for key, raw in patch.items():
        entry = entries.get(key)
        if entry is None:
            raise ApiError("invalid_request", f"unknown parameter {key}", 400)
        text = str(raw)
        if entry.type in ("int", "integer"):
            try:
                int(text)
            except ValueError:
                raise ApiError("invalid_request", f"{key} must be an integer", 400) from None
        elif entry.type in ("float", "number"):
            try:
                float(text)
            except ValueError:
                raise ApiError("invalid_request", f"{key} must be a number", 400) from None
        elif entry.type in ("bool", "boolean"):
            if text.lower() not in ("true", "false", "1", "0"):
                raise ApiError("invalid_request", f"{key} must be a boolean", 400)
        if entry.choices and text not in entry.choices:
            raise ApiError("invalid_request", f"{key}={text} not in choices", 400)


def _draft_version(db: Session, machine_id: str) -> int:
    return int(
        db.query(CfgMachineDraft)
        .filter(CfgMachineDraft.machine_id == machine_id)
        .count()
    )


def put_draft(db: Session, machine_id: str, patch: dict[str, str], *, base_version: int, actor: str) -> dict:
    """保存草稿：校验不合法 → 400 不落库；base_version 过期 → 409（乐观锁）。

    读取面把密钥类键打成 `***`，前端原样回传时**不能**把 `***` 写回库里——那样
    会把真密钥覆盖成字面量。MASK 值的既有行按「未修改」处理。
    """
    _machine_profile(db, machine_id)  # 机器存在性
    _validate_patch(patch)
    current = _draft_version(db, machine_id)
    if base_version != current:
        raise ApiError("conflict", f"draft version changed: expected {base_version}, got {current}", 409)
    applied: list[str] = []
    for key, raw in patch.items():
        row = db.scalar(
            select(CfgMachineDraft).where(
                CfgMachineDraft.machine_id == machine_id, CfgMachineDraft.param_key == key
            )
        )
        if str(raw) == MASK and row is not None:
            continue  # 读取面打码值回传：保持原值不动
        if row is None:
            row = CfgMachineDraft(machine_id=machine_id, param_key=key)
            db.add(row)
        row.value = str(raw)
        row.updated_by = actor
        row.updated_at = utcnow()
        applied.append(key)
    db.add(OpsAudit(actor=actor, action="machine.draft.set", profile=machine_id, fields=sorted(applied), at=utcnow()))
    db.commit()
    # 回显打码：密钥类键只确认「写进去了」，不把真值回给浏览器。
    return mask(dict(patch))


def get_draft(db: Session, machine_id: str) -> dict:
    rows = db.scalars(
        select(CfgMachineDraft).where(CfgMachineDraft.machine_id == machine_id)
    ).all()
    return {
        "version": len(rows),
        "values": mask({row.param_key: row.value for row in rows}),
        "updated_by": rows[-1].updated_by if rows else "",
        "updated_at": rows[-1].updated_at.isoformat() if rows else None,
    }


def clear_draft(db: Session, machine_id: str, *, actor: str) -> None:
    for row in db.scalars(
        select(CfgMachineDraft).where(CfgMachineDraft.machine_id == machine_id)
    ).all():
        db.delete(row)
    db.add(OpsAudit(actor=actor, action="machine.draft.clear", profile=machine_id, fields=[], at=utcnow()))
    db.commit()


def delete_draft_keys(
    db: Session,
    machine_id: str,
    keys: list[str],
    *,
    base_version: int,
    actor: str,
) -> dict:
    """批量删除草稿键（P0-b「一键移除不兼容键」）。

    与 :func:`put_draft` 共用 ``version = 草稿行数`` 的乐观锁：base_version 过期 →
    409。只删 ``cfg_machine_draft`` 行，不碰 ``cfg_machine_value``（actual 回报）
    与任何表结构；删除不存在的键视为 no-op，仍按请求键回显 removed 子集。
    """
    _machine_profile(db, machine_id)  # 机器存在性
    wanted = {str(key) for key in keys if str(key)}
    if not wanted:
        raise ApiError("invalid_request", "keys must not be empty", 400)
    current = _draft_version(db, machine_id)
    if base_version != current:
        raise ApiError("conflict", f"draft version changed: expected {base_version}, got {current}", 409)

    removed: list[str] = []
    for row in db.scalars(
        select(CfgMachineDraft).where(CfgMachineDraft.machine_id == machine_id)
    ).all():
        if row.param_key in wanted:
            db.delete(row)
            removed.append(row.param_key)
    db.add(
        OpsAudit(
            actor=actor,
            action="machine.draft.delete_keys",
            profile=machine_id,
            fields=sorted(removed),
            at=utcnow(),
        )
    )
    db.commit()
    result = get_draft(db, machine_id)
    result["removed"] = sorted(removed)
    return result


# ---- D6：下发与回滚（ack 快照） -------------------------------------------


def deploy(
    db: Session,
    machine_id: str,
    rows: list[str] | None,
    mode: str,
    *,
    actor: str,
    confirm_word: str = "",
) -> dict:
    """push=期望值+草稿叠加；rollback=最近 ack 成功版本快照重新下发。"""
    machine = BasMachineRepository(db).get(machine_id)
    if machine is None:
        raise KeyError(machine_id)
    # 风控：push 会改变线上配置，非 canary 机器需显式确认词；rollback 是回到
    # 曾经 ack 成功的快照（更保守），不额外要求确认词。
    if mode == "push" and machine.role != "canary" and confirm_word != machine_id:
        raise ApiError("forbidden", f"confirm_word must be {machine_id} for non-canary machines", 403)

    if mode == "rollback":
        snapshot = (
            db.scalars(
                select(CfgAgentConfigVersion)
                .where(
                    CfgAgentConfigVersion.machine_id == machine_id,
                    CfgAgentConfigVersion.yaml_hash.startswith("ack:"),
                )
                .order_by(CfgAgentConfigVersion.config_version.desc())
            ).all()
        )
        # 只有 ack 成功的快照才能作为回滚目标（ack 在 yaml_hash 上打标记）。
        if not snapshot:
            raise ApiError("conflict", "no acked snapshot to roll back to", 409)
        source_text = snapshot[0].yaml_text
        source_env_text = snapshot[0].env_text or ""
    elif mode == "push":
        source_text = None
        source_env_text = None
    else:
        raise ApiError("invalid_request", f"unknown deploy mode {mode}", 400)

    allowed = set(rows) if rows else None
    version, _etag, text, _env_text = agent_config_service.render_target(
        db,
        machine_id,
        patch=allowed,
        source_text=source_text,
        source_env_text=source_env_text,
    )
    restored = machine.role
    db.add(
        OpsAudit(
            actor=actor,
            action="machine.config.deploy",
            profile=machine_id,
            fields=sorted(allowed) if allowed else [],
            at=utcnow(),
        )
    )
    db.commit()
    return {"config_version": version, "mode": mode, "machine_id": machine_id, "role": restored}
