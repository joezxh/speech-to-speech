"""把参数目录播种材料（YAML）灌进元数据表的通用工具。

运行时**不读**目录 YAML——`catalog_service` / `_schema` 只认数据库。这里提供的
灌库能力给三类调用方用：

- 运维：一次性播种 / 重置（也可用 `docs/scene/parameter-catalog-seed.sql`）；
- CI 校验脚本：需要把「注入的坏目录」灌进临时库再校验；
- 测试：每个用例把目录恢复到已知状态。

字段口径与 `scripts/generate_catalog_seed_sql.py` 保持一致：`default_value` 用
TEXT 存（标量字符串化、复杂值 JSON），choices/source_priority 用 JSON 列。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy.orm import Session

CATALOG_VERSION = "s2s-parameter-catalog-v1"


def scalar_text(value: Any) -> str | None:
    """default_value 的入库形态：标量字符串化，复杂值 JSON，None 保持 NULL。"""
    if value is None:
        return None
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def clear(session: Session) -> None:
    """清空两张元数据表（重置为「未播种」）。"""
    from app.models.meta_catalog import MetaCatalogConsoleEntry, MetaCatalogEntry

    session.query(MetaCatalogEntry).delete()
    session.query(MetaCatalogConsoleEntry).delete()


def invalidate_caches() -> None:
    from app.config import _schema
    from app.services import catalog_service

    catalog_service.invalidate()
    _schema.invalidate()


def seed_from_document(session: Session, payload: dict[str, Any], *, reset: bool = True) -> tuple[int, int]:
    """把一份目录文档（parameters / console_parameters 两段）灌进库。

    返回 (parameters 行数, console_parameters 行数)。
    """
    from app.models.meta_catalog import MetaCatalogConsoleEntry, MetaCatalogEntry

    if reset:
        clear(session)

    schema_version = str(payload.get("schema") or CATALOG_VERSION)
    generated_from = str(payload.get("generated_from") or "")
    generated_at = str(payload.get("generated_at") or "")

    params = payload.get("parameters") or []
    console = payload.get("console_parameters") or []
    for item in params:
        session.add(
            MetaCatalogEntry(
                catalog_version=schema_version,
                stage=item["stage"],
                backend=item.get("backend"),
                name=item["name"],
                param_type=item.get("type") or "string",
                default_value=scalar_text(item.get("default")),
                choices_json=list(item.get("choices") or []),
                is_required=bool(item.get("required", False)),
                source_priority=list(item.get("source_priority") or []),
                effect=str(item.get("effect") or ""),
                exposure=str(item.get("exposure") or "expert"),
                impact=str(item.get("impact") or ""),
                change_cost=str(item.get("change_cost") or ""),
                risk=item.get("risk"),
                source_ref=str(item.get("source_ref") or ""),
                what=str(item.get("what") or ""),
                scope=str(item.get("scope") or ""),
                product_baseline=item.get("product_baseline"),
                anchor=str(item.get("anchor") or ""),
                generated_from=generated_from,
                generated_at=generated_at,
            )
        )
    for item in console:
        session.add(
            MetaCatalogConsoleEntry(
                catalog_version=schema_version,
                stage=item["stage"],
                name=item["name"],
                env_name=str(item.get("env") or item["name"].upper()),
                param_type=item.get("type") or "string",
                choices_json=list(item.get("choices") or []),
                minimum=item.get("minimum"),
                maximum=item.get("maximum"),
                is_required=bool(item.get("required", False)),
                source_priority=list(item.get("source_priority") or []),
                effect=str(item.get("effect") or "hot"),
                exposure=str(item.get("exposure") or "basic"),
                impact=str(item.get("impact") or ""),
                change_cost=str(item.get("change_cost") or ""),
                risk=item.get("risk"),
                source_ref=str(item.get("source_ref") or ""),
                what=str(item.get("what") or ""),
            )
        )
    session.commit()
    invalidate_caches()
    return len(params), len(console)


def seed_from_yaml(session: Session, path: Path | str, *, reset: bool = True) -> tuple[int, int]:
    payload = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    if not isinstance(payload, dict):
        raise ValueError(f"{path} 顶层不是映射")
    return seed_from_document(session, payload, reset=reset)
