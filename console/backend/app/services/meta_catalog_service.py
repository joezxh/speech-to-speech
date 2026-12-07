"""参数元数据业务层（设计 2026-12-07 §3.4）。

三条规矩：

1. **写后必须失效两级缓存**——`_schema`（console 段登记表）与 `catalog_service`
   （parameters 段目录）各自独立缓存，只失效一个会让运行中的控制台读到旧元数据。
2. **唯一性冲突要区分「活跃行」与「软删行」**——部分唯一索引允许同名软删行存在，
   冲突时提示「可恢复」而不是笼统报错。
3. **校验在 schema 层做**（Pydantic），这里只处理跨字段与跨行约束。
"""

from __future__ import annotations

from typing import Any

import yaml
from sqlalchemy.orm import Session

from app.config import _schema
from app.repositories.meta_catalog_repository import MetaCatalogRepository
from app.schemas.meta_catalog import ConsoleEntryRequest, ParametersEntryRequest
from app.services import catalog_service

CATALOG_VERSION = "s2s-parameter-catalog-v1"

REQUEST_MODEL_BY_SOURCE = {
    "parameters": ParametersEntryRequest,
    "console": ConsoleEntryRequest,
}


class MetaCatalogError(ValueError):
    """元数据不合法：不存在、唯一性冲突等（调用方据此回 400/404/409）。"""


def _invalidate_caches() -> None:
    _schema.invalidate()
    catalog_service.invalidate()


def _repo(session: Session, source: str) -> MetaCatalogRepository:
    try:
        return MetaCatalogRepository(session, source)
    except ValueError as exc:
        raise MetaCatalogError(str(exc)) from exc


def _as_dict(payload) -> dict[str, Any]:
    return payload.model_dump(exclude_unset=False)


def _filter_to_model(model, data: dict[str, Any]) -> dict[str, Any]:
    """剔除 ORM 模型不认识的字段（两段 schema 字段集合不同）。"""
    known = {c.name for c in model.__table__.columns}
    return {k: v for k, v in data.items() if k in known}


def list_page(
    session: Session,
    source: str,
    *,
    stage: str | None = None,
    backend: str | None = None,
    exposure: str | None = None,
    q: str | None = None,
    include_deleted: bool = False,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    repo = _repo(session, source)
    filters = dict(
        stage=stage, backend=backend, exposure=exposure, q=q, include_deleted=include_deleted
    )
    total = repo.count(**filters)
    rows = repo.list(**filters, offset=(page - 1) * page_size, limit=page_size)
    return {
        "source": source,
        "items": [_row_to_json(row) for row in rows],
        "total": total,
        "page": page,
        "pageSize": page_size,
    }


def get(session: Session, source: str, row_id: int):
    row = _repo(session, source).get(row_id)
    if row is None:
        raise MetaCatalogError(f"{source} 段不存在 id={row_id} 的条目")
    return row


def create(session: Session, source: str, payload):
    repo = _repo(session, source)
    data = _as_dict(payload)
    backend = data.get("backend") if source == "parameters" else None
    conflict = repo.find_conflict(stage=data["stage"], backend=backend, name=data["name"])
    if conflict is not None:
        if conflict.is_deleted:
            raise MetaCatalogError(
                f"已存在同名的已删除条目（id={conflict.id}），可恢复后再编辑"
            )
        raise MetaCatalogError(f"已存在同名条目：{data['stage']}.{data['name']}")

    model = repo.model
    row = model(catalog_version=CATALOG_VERSION, **_filter_to_model(model, data))
    repo.add(row)
    _invalidate_caches()
    return row


def update(session: Session, source: str, row_id: int, payload):
    repo = _repo(session, source)
    row = repo.get(row_id)
    if row is None:
        raise MetaCatalogError(f"{source} 段不存在 id={row_id} 的条目")

    data = _as_dict(payload)
    backend = data.get("backend") if source == "parameters" else None
    conflict = repo.find_conflict(
        stage=data["stage"], backend=backend, name=data["name"], exclude_id=row_id
    )
    if conflict is not None:
        if conflict.is_deleted:
            raise MetaCatalogError(
                f"已存在同名的已删除条目（id={conflict.id}），可恢复后再编辑"
            )
        raise MetaCatalogError(f"已存在同名条目：{data['stage']}.{data['name']}")

    for field, value in _filter_to_model(repo.model, data).items():
        setattr(row, field, value)
    repo.commit(row)
    _invalidate_caches()
    return row


def soft_delete(session: Session, source: str, row_id: int):
    repo = _repo(session, source)
    row = repo.get(row_id)
    if row is None:
        raise MetaCatalogError(f"{source} 段不存在 id={row_id} 的条目")
    repo.soft_delete(row)
    _invalidate_caches()
    return row


def restore(session: Session, source: str, row_id: int):
    repo = _repo(session, source)
    row = repo.get(row_id)
    if row is None:
        raise MetaCatalogError(f"{source} 段不存在 id={row_id} 的条目")
    if not row.is_deleted:
        raise MetaCatalogError(f"id={row_id} 未被删除，无需恢复")
    repo.restore(row)
    _invalidate_caches()
    return row


def _row_to_json(row) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for column in row.__table__.columns:
        value = getattr(row, column.name)
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        out[column.name] = value
    out["key"] = row.key
    return out


def _row_to_yaml_entry(row, source: str) -> dict[str, Any]:
    """把行转成 catalog YAML 的条目形态（snake_case，与原文件一致）。"""
    if source == "parameters":
        return {
            "stage": row.stage,
            "backend": row.backend,
            "name": row.name,
            "type": row.param_type,
            "default": row.default_value,
            "choices": list(row.choices_json or []),
            "required": bool(row.is_required),
            "source_priority": list(row.source_priority or []),
            "effect": row.effect,
            "exposure": row.exposure,
            "impact": row.impact,
            "change_cost": row.change_cost,
            "risk": row.risk,
            "source_ref": row.source_ref,
            "what": row.what,
            "scope": row.scope,
            "product_baseline": row.product_baseline,
            "anchor": row.anchor,
        }
    return {
        "stage": row.stage,
        "name": row.name,
        "env": row.env_name,
        "type": row.param_type,
        "choices": list(row.choices_json or []),
        "minimum": row.minimum,
        "maximum": row.maximum,
        "required": bool(row.is_required),
        "source_priority": list(row.source_priority or []),
        "effect": row.effect,
        "exposure": row.exposure,
        "impact": row.impact,
        "change_cost": row.change_cost,
        "risk": row.risk,
        "source_ref": row.source_ref,
        "what": row.what,
    }


def export_yaml(session: Session, source: str | None) -> str:
    """导出为 catalog YAML 文本；source 为 None 时返回完整文档（两段都含）。"""
    document: dict[str, Any] = {"schema": CATALOG_VERSION}
    sources = ("parameters", "console") if source is None else (source,)
    for name in sources:
        rows = _repo(session, name).list(include_deleted=False)
        document[f"{name}_parameters" if name == "console" else "parameters"] = [
            _row_to_yaml_entry(row, name) for row in rows
        ]
    if "console_parameters" in document:
        # 保持原文件段名顺序：parameters 在前，console_parameters 在后。
        ordered = {"schema": document["schema"]}
        ordered["parameters"] = document.get("parameters", [])
        ordered["console_parameters"] = document["console_parameters"]
        document = ordered
    return yaml.safe_dump(document, allow_unicode=True, sort_keys=False, default_flow_style=False)
