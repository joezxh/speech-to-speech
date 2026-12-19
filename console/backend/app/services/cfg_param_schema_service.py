"""参数 schema 消费者：类型/choices 以模型后端注册为首选，DB 参数目录兜底。

schema 首选来自 `mdl_backend.param_schema`（由种子/agent 快照维护）；快照为空时
回退 console 数据库的参数目录 `meta_catalog_entry`（`catalog_service`）。盘上的
`parameter-catalog.yaml` 已不再是运行时依赖——未播种时 `catalog_service.load()`
是 fail-closed 的，这里不再吞异常假装「没有 schema」。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.mdl_registry import MdlBackend


def _schemas(db: Session) -> dict[str, dict]:
    rows = db.scalars(select(MdlBackend.param_schema)).all()
    return [row for row in rows if isinstance(row, dict)]


def _catalog_entries() -> dict[str, Any]:
    """参数目录（parameters 段）唯一来源：meta_catalog_entry。"""
    from app.services import catalog_service  # noqa: PLC0415 - 避免环

    return catalog_service.load().by_key()


def all_param_keys(db: Session) -> set[str]:
    keys: set[str] = set()
    for schema in _schemas(db):
        keys.update(schema)
    if keys:
        return keys
    keys.update(_catalog_entries())
    return keys


def resolve_schema(db: Session, kind: str) -> dict:
    """kind 是后端键（`tts.qwen3`）或 stage（`tts`）；返回该后端参数定义。"""
    if "." in kind:
        row = db.scalar(
            select(MdlBackend.param_schema).where(MdlBackend.backend_name == kind)
        )
        if row:
            return row
    merged: dict[str, Any] = {}
    rows = db.scalars(
        select(MdlBackend.param_schema).where(MdlBackend.kind == kind)
    ).all()
    for row in rows:
        if isinstance(row, dict):
            merged.update(row)
    return merged


def _catalog_definition(key: str) -> dict | None:
    entry = _catalog_entries().get(key)
    if entry is None:
        return None
    return {
        "type": getattr(entry, "type", "string"),
        "choices": list(getattr(entry, "choices", []) or []),
        "default": getattr(entry, "default", None),
    }


def _find_definition(db: Session, key: str) -> dict | None:
    for schema in _schemas(db):
        if key in schema and isinstance(schema[key], dict):
            return schema[key]
    return _catalog_definition(key)


def default_for_key(db: Session, key: str) -> Any:
    definition = _find_definition(db, key)
    return None if definition is None else definition.get("default")


def validate_param(db: Session, key: str, value: Any) -> tuple[bool, str]:
    """返回 (是否合法, 错误说明)；schema 缺失时只接受字符串，不误拒。"""
    definition = _find_definition(db, key)
    if definition is None:
        return True, ""
    expected = str(definition.get("type") or "string").lower()
    choices = definition.get("choices")
    if expected in ("integer", "int", "number", "float"):
        try:
            number = float(value)
        except (TypeError, ValueError):
            return False, f"{key} expects a number"
        if expected in ("integer", "int") and number != int(number):
            return False, f"{key} expects an integer"
    elif expected in ("boolean", "bool"):
        if isinstance(value, str) and value.lower() not in ("true", "false", "1", "0"):
            return False, f"{key} expects a boolean"
        if not isinstance(value, (bool, int, str)):
            return False, f"{key} expects a boolean"
    elif not isinstance(value, (str, int, float)):
        return False, f"{key} expects a string"
    if choices:
        allowed = {str(choice) for choice in choices}
        if str(value) not in allowed:
            return False, f"{key} must be one of {', '.join(sorted(allowed))}"
    return True, ""
