"""前台设置的读写与校验（spec 2026-11-28 §后端 3）。

校验口径与 `app/services/cfg_config_service.py` 一致：**任一项非法就整批拒绝**，
一项都不落库。值按字段目录的类型强转，类型由目录决定，不由客户端声明。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.repositories.ops_audit_repository import OpsAuditRepository
from app.repositories.cfg_front_setting_repository import CfgFrontSettingRepository
from app.schemas.common import iso_utc
from app.services.cfg_front_setting_catalog import (
    FIELD_BY_KEY,
    FIELD_CATALOG,
    TEXTAREA_MAX,
    defaults,
    field_out,
)
from app.services import hot_update_service

VALUE_TYPES = {"number": "float", "select": "str", "textarea": "str", "text": "str", "switch": "bool"}


class FrontSettingError(ValueError):
    """设置值不合法。router 层映射成 400。"""


def _coerce(key: str, raw: Any) -> tuple[str, str]:
    """返回值字符串与它的类型；不合法抛 FrontSettingError。"""
    field = FIELD_BY_KEY[key]
    kind = field["type"]
    if kind == "number":
        try:
            number = float(raw)
        except (TypeError, ValueError) as exc:
            raise FrontSettingError(f"{key} 期望数值") from exc
        if field["min"] is not None and number < field["min"]:
            raise FrontSettingError(f"{key} 不得小于 {field['min']}")
        if field["max"] is not None and number > field["max"]:
            raise FrontSettingError(f"{key} 不得大于 {field['max']}")
        return str(number), "float"
    if kind == "switch":
        text = str(raw).strip().lower()
        if text in ("1", "true", "yes", "on"):
            return "true", "bool"
        if text in ("0", "false", "no", "off", ""):
            return "false", "bool"
        raise FrontSettingError(f"{key} 期望布尔值")
    text = "" if raw is None else str(raw)
    if kind == "select":
        options = field["opts"]
        if isinstance(options, list) and options and text not in options:
            raise FrontSettingError(f"{key} 只能是 {', '.join(options)} 之一")
    if kind == "textarea" and len(text) > TEXTAREA_MAX:
        raise FrontSettingError(f"{key} 不得长于 {TEXTAREA_MAX} 字")
    return text, VALUE_TYPES[kind]


def _cast_back(stored: dict[str, str]) -> dict[str, Any]:
    """把库里的字符串按目录类型还原成 JSON 值。"""
    out: dict[str, Any] = {}
    for key, value in stored.items():
        field = FIELD_BY_KEY.get(key)
        if field is None:
            continue
        if field["type"] == "number":
            try:
                out[key] = float(value)
            except ValueError:
                out[key] = value
        elif field["type"] == "switch":
            out[key] = value.strip().lower() in ("1", "true", "yes", "on")
        else:
            out[key] = value
    return out


def read_front(db: Session) -> dict[str, Any]:
    repo = CfgFrontSettingRepository(db)
    rows = repo.all()
    stored = {row.config_key: row.value for row in rows}
    latest = max(rows, key=lambda row: row.updated_at) if rows else None
    merged = defaults()
    merged.update(_cast_back(stored))
    return {
        "fields": [field_out(field) for field in FIELD_CATALOG],
        "values": merged,
        "defaults": defaults(),
        "updatedAt": iso_utc(latest.updated_at) if latest else None,
        "updatedBy": latest.updated_by if latest else None,
    }


def _set_path(target: dict[str, Any], path: str, value: Any) -> None:
    parts = path.split(".")
    node = target
    for part in parts[:-1]:
        child = node.get(part)
        if not isinstance(child, dict):
            child = {}
            node[part] = child
        node = child
    node[parts[-1]] = value


def build_session_patch(values: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """本次变更 → session.update patch；共享路径由 patchOwner 优先。

    只收集白名单字段：voice / speaker 等 audio.output.* 不可热更，绝不拼进 patch。
    返回 (patch, overridden)，overridden 是被 owner 覆盖、未下发的别名键。
    """
    hot_keys = {
        key for key in values
        if key in FIELD_BY_KEY and FIELD_BY_KEY[key]["hot"]
    }
    session: dict[str, Any] = {}
    overridden: list[str] = []
    for key, value in values.items():
        if key not in hot_keys:
            continue
        field = FIELD_BY_KEY[key]
        owner = field["patchOwner"]
        if key != owner and owner in values:
            overridden.append(key)
            continue
        _set_path(session, field["patch"], value)
    return session, sorted(overridden)


def update_front(db: Session, payload: dict[str, Any], *, actor: str) -> dict[str, Any]:
    repo = CfgFrontSettingRepository(db)
    # 先整批校验：任一项非法就整批拒绝，一项都不落库。
    planned: list[tuple[str, str, str]] = []
    for key, raw in payload.items():
        if key not in FIELD_BY_KEY:
            raise FrontSettingError(f"未知的设置项 {key}")
        if raw is None:
            planned.append((key, "", ""))  # 删行
            continue
        value, value_type = _coerce(key, raw)
        planned.append((key, value, value_type))
    for key, value, value_type in planned:
        if value_type == "":
            repo.delete(key)
        else:
            repo.upsert(config_key=key, value=value, actor=actor)

    OpsAuditRepository(db).record(
        actor=actor, role="", action="settings.front.update", profile="console",
        fields=sorted(payload.keys()),
    )
    snapshot = read_front(db)

    # 保存成功不等于生效：只有真实 ack 的字段才进 applied；白名单外显式 notApplied。
    hot_keys = sorted(
        key for key, _, value_type in planned
        if value_type != "" and FIELD_BY_KEY[key]["hot"]
    )
    not_applied = sorted(
        key for key, _, value_type in planned
        if value_type != "" and not FIELD_BY_KEY[key]["hot"]
    )
    changed = _cast_back({key: value for key, value, vt in planned if vt != ""})
    session_patch, overridden = build_session_patch(changed)
    applied: list[str] = []
    hot_error: str | None = None
    if session_patch:
        try:
            result = hot_update_service.update(
                db, "console", scope="all", target=None,
                session=session_patch, actor=actor, role="",
            )
        except ApiError as exc:
            hot_error = f"{exc.code}: {exc.message}"
        else:
            failed = result.get("failed") or []
            if failed:
                hot_error = f"{len(failed)} 个连接未生效"
            else:
                applied = [key for key in hot_keys if key not in overridden]

    snapshot["applied"] = applied
    snapshot["notApplied"] = not_applied
    snapshot["overridden"] = overridden
    snapshot["hotUpdateError"] = hot_error
    snapshot["hotUpdateHint"] = (
        hot_update_service.HINT if (not_applied or hot_error) else None
    )
    return snapshot


def reset_front(db: Session, *, actor: str) -> dict[str, Any]:
    CfgFrontSettingRepository(db).clear()
    OpsAuditRepository(db).record(
        actor=actor, role="", action="settings.front.reset", profile="console", fields=[],
    )
    return {
        "values": defaults(),
        "applied": [],
        "updatedAt": None,
        "updatedBy": None,
    }
