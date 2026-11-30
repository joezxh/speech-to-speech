"""前台设置的读写与校验（spec 2026-11-28 §后端 3）。

校验口径与 `app/services/cfg_config_service.py` 一致：**任一项非法就整批拒绝**，
一项都不落库。值按字段目录的类型强转，类型由目录决定，不由客户端声明。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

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
from app.services.hot_update_service import hot_whitelisted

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
            repo.upsert(config_key=key, value=value, value_type=value_type, actor=actor)
    applied = sorted(
        key for key, _, value_type in planned
        if value_type != "" and hot_whitelisted(FIELD_BY_KEY[key]["patch"])
    )
    OpsAuditRepository(db).record(
        actor=actor, role="", action="settings.front.update", profile="console",
        fields=sorted(payload.keys()),
    )
    snapshot = read_front(db)
    snapshot["applied"] = applied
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
