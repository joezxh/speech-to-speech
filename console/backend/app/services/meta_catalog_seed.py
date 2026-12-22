"""把参数目录播种材料（YAML）灌进元数据表。

运行时不读目录 YAML；这里只负责把 `parameters` 段写进 `mdl_parameter_catalog`。
控制台配置键的定义已迁入 `cfg_config`，不再写 console catalog 表。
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
    """清空参数元数据表（重置为「未播种」）。"""
    from app.models.cfg_config import CfgConfig
    from app.models.meta_catalog import MetaCatalogEntry

    session.query(MetaCatalogEntry).delete()


def invalidate_caches() -> None:
    from app.config import _schema
    from app.services import catalog_service

    catalog_service.invalidate()
    _schema.invalidate()


def seed_from_document(session: Session, payload: dict[str, Any], *, reset: bool = True) -> int:
    """把参数目录文档灌进元数据表。返回 parameters 行数。"""
    from app.models.cfg_config import CfgConfig
    from app.models.meta_catalog import MetaCatalogEntry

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
        config_key = item["stage"] + "." + item["name"]
        row = session.query(CfgConfig).filter(CfgConfig.config_key == config_key).one_or_none()
        if row is None:
            row = CfgConfig(config_key=config_key)
            session.add(row)
        row.value = scalar_text(item.get("default")) or ""
        row.description = str(item.get("what") or "")
        row.env_name = str(item.get("env") or item["name"].upper())
        row.param_type = str(item.get("type") or "string")
        row.choices_json = list(item.get("choices") or [])
        row.minimum = item.get("minimum")
        row.maximum = item.get("maximum")
        row.stage = str(item.get("stage") or "")
        row.restart_required = str(item.get("effect") or "") == "startup"
    session.commit()
    invalidate_caches()
    return len(params)


def load_catalog_document(path: Path | None = None) -> dict[str, Any]:
    path = path or Path(__file__).resolve().parents[2] / "app" / "seed_data" / "parameter-catalog.yaml"
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}

def seed_from_yaml(session: Session, path: Path, *, reset: bool = True) -> int:
    """测试/运维兼容入口：从 YAML 文件播种参数目录。"""
    with path.open(encoding="utf-8") as fh:
        payload = yaml.safe_load(fh) or {}
    return seed_from_document(session, payload, reset=reset)
