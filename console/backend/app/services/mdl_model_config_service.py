"""按模型卡解析部署参数：完整参数描述 + 自动回填默认值。

供部署页参数设置弹窗使用：选中已注册的 STT/LLM/TTS（含 VAD）模型后，返回
该模型对应 stage 的全部可配置参数（目录共享参数 + 当前后端参数 + 后端
param_schema 兜底补齐），以及 `backend` / `model_name` / `base_url` / `api_key`
等默认值映射。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.mdl_registry import MdlBackend, MdlCard, MdlProvider
from app.repositories import mdl_registry_repository as repo
from app.services import catalog_service

ENGINE_STAGES = ("stt", "llm", "tts", "vad")

# 旧目录/控制台标签 → 代码注册表 backend 名（与前端 deploy.viewmodel 保持一致）。
BACKEND_ALIASES: dict[str, str] = {
    "openai_compatible": "openai",
    "voxcpm2": "voxcpm",
}

_TYPE_MAP = {
    "number": "float",
    "int": "integer",
    "bool": "boolean",
    "any": "string",
}


def canonical_backend(value: str | None) -> str | None:
    if not value:
        return value
    return BACKEND_ALIASES.get(value, value)


def normalize_backend_key(kind: str, backend_name: str | None) -> tuple[str, str]:
    """返回 (backend_key, canonical_bare_backend)。"""
    raw = str(backend_name or "").strip()
    if not raw:
        return "", ""
    if "." in raw:
        _, bare = raw.split(".", 1)
    else:
        bare = raw
    bare = canonical_backend(bare) or ""
    return (f"{kind}.{bare}" if bare else ""), bare


def _backend_of(db: Session, kind: str, backend_name: str | None) -> tuple[MdlBackend | None, str, str]:
    backend_key, bare = normalize_backend_key(kind, backend_name)
    if not backend_key:
        return None, "", ""
    row = repo.get_mdl_backend(db, backend_key)
    if row is None:
        # 兼容历史库里仍使用旧标签的后端名。
        for alias, canonical in BACKEND_ALIASES.items():
            if canonical == bare:
                row = repo.get_mdl_backend(db, f"{kind}.{alias}")
                if row is not None:
                    break
    return row, backend_key, bare


def _provider_of(db: Session, provider_id: str | None) -> MdlProvider | None:
    if not provider_id:
        return None
    return db.scalar(select(MdlProvider).where(MdlProvider.provider_id == provider_id))


def _catalog_entries(stage: str, backend: str) -> list[Any]:
    try:
        loaded = catalog_service.load()
    except catalog_service.CatalogError as exc:
        raise ApiError("catalog_not_seeded", str(exc), 503) from exc
    if not loaded.available:
        raise ApiError("catalog_unavailable", loaded.hint or "catalog not available", 503)

    selected: dict[str, Any] = {}
    # 先放共享参数，再让当前后端专属参数覆盖同名 key（避免重复显示）。
    for entry in loaded.entries:
        if entry.stage != stage:
            continue
        if entry.backend is None:
            selected[entry.key] = entry
    for entry in loaded.entries:
        if entry.stage != stage:
            continue
        entry_backend = canonical_backend(entry.backend)
        if entry_backend == backend or entry.backend == backend:
            selected[entry.key] = entry
    return list(selected.values())


def _entry_json(entry: Any) -> dict[str, Any]:
    return {
        "key": entry.key,
        "stage": entry.stage,
        "backend": canonical_backend(entry.backend),
        "name": entry.name,
        "type": entry.type,
        "default": entry.default,
        "choices": list(entry.choices or []),
        "required": bool(entry.required),
        "effect": entry.effect,
        "exposure": entry.exposure,
        "scope": entry.scope,
        "impact": entry.impact,
        "changeCost": entry.change_cost,
        "risk": entry.risk,
        "what": entry.what,
        "sourceRef": entry.source_ref,
        "capabilityKey": getattr(entry, "capability_key", None),
        "valueSource": getattr(entry, "value_source", "static"),
        "dependsOn": list(getattr(entry, "depends_on", None) or []),
        "mutexGroup": getattr(entry, "mutex_group", None),
        "defaultPolicy": getattr(entry, "default_policy", "model_then_catalog"),
        "unit": getattr(entry, "unit", None),
        "step": getattr(entry, "step", None),
        "uiGroup": getattr(entry, "ui_group", None),
        "capabilityOrder": getattr(entry, "capability_order", 0),
    }


def _schema_type(value: Any) -> str:
    text = str(value or "string").lower()
    return _TYPE_MAP.get(text, text)


def _synthetic_param(stage: str, backend: str, leaf: str, schema: dict[str, Any]) -> dict[str, Any]:
    help_text = str(schema.get("help") or "")
    low = leaf.lower()
    is_secret = "api_key" in low or "apikey" in low or low == "token" or low.endswith("_token")
    is_connection = any(h in low for h in ("model_name", "base_url", "baseurl", "api_base", "endpoint", "backend"))
    exposure = "ops" if is_secret else ("advanced" if is_connection else "expert")
    return {
        "key": f"{stage}.{leaf}",
        "stage": stage,
        "backend": backend,
        "name": leaf,
        "type": _schema_type(schema.get("type")),
        "default": schema.get("default"),
        "choices": list(schema.get("choices") or []),
        "required": False,
        "effect": "startup",
        "exposure": exposure,
        "scope": "model",
        "impact": "pipeline",
        "changeCost": "restart",
        "risk": help_text,
        "what": help_text or f"{stage} 后端参数 {leaf}",
        "sourceRef": f"mdl_backend:{stage}.{backend}.{leaf}",
        "capabilityKey": None, "valueSource": "static", "dependsOn": [], "mutexGroup": None,
        "defaultPolicy": "model_then_catalog", "unit": None, "step": None, "uiGroup": None,
        "capabilityOrder": 0,
    }


def _default_load_value(default_load: dict[str, Any], leaf: str) -> Any:
    if leaf in default_load:
        return default_load[leaf]
    low = leaf.lower()
    for key, value in default_load.items():
        k = str(key).lower()
        if k == low or low.endswith(f"_{k}") or low.endswith(k):
            return value
    return None


def _text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, dict)):
        return None
    text = str(value)
    return text if text != "" else None


def _is_model_name(leaf: str) -> bool:
    low = leaf.lower()
    if "file" in low:
        return False
    return low == "model" or low == "model_name" or low.endswith("_model") or low.endswith("_model_name")


def _is_base_url(leaf: str) -> bool:
    low = leaf.lower()
    return low in {"base_url", "baseurl", "api_base", "endpoint", "url"} or low.endswith(
        ("_base_url", "_baseurl")
    )


def _is_api_key(leaf: str) -> bool:
    low = leaf.lower()
    return low in {"api_key", "apikey"} or low.endswith(("_api_key", "_apikey"))


def _resolve_defaults(
    stage: str,
    backend: str,
    card: MdlCard,
    provider: MdlProvider | None,
    params: list[dict[str, Any]],
    schema: dict[str, Any],
) -> dict[str, str]:
    defaults: dict[str, str] = {}
    default_load = dict(card.default_load_params or {})
    model_names = [part.strip() for part in str(card.model_names or "").split(";") if part.strip()]
    model_fallback = card.repo_id or (model_names[0] if model_names else None)

    schema_by_leaf: dict[str, dict[str, Any]] = {}
    for full_key, spec in (schema or {}).items():
        leaf = str(full_key).split(".", 1)[1] if "." in str(full_key) else str(full_key)
        if isinstance(spec, dict):
            schema_by_leaf[leaf] = spec

    for param in params:
        key = param["key"]
        leaf = str(param["name"])
        schema_spec = schema_by_leaf.get(leaf, {})
        value: Any = None

        if key == f"{stage}.backend":
            value = backend
        elif _is_model_name(leaf):
            value = _default_load_value(default_load, leaf)
            if _text(value) is None:
                value = model_fallback
            if _text(value) is None:
                value = schema_spec.get("default")
        elif _is_base_url(leaf):
            if provider is not None and _text(provider.baseurl) is not None:
                value = provider.baseurl
            else:
                value = _default_load_value(default_load, leaf)
            if _text(value) is None:
                value = schema_spec.get("default", param.get("default"))
        elif _is_api_key(leaf):
            if provider is not None and _text(provider.apikey) is not None:
                value = provider.apikey
            else:
                value = _default_load_value(default_load, leaf)
            if _text(value) is None:
                value = schema_spec.get("default", param.get("default"))
        else:
            value = _default_load_value(default_load, leaf)
            if _text(value) is None:
                value = schema_spec.get("default", param.get("default"))

        text = _text(value)
        if text is not None:
            defaults[key] = text

    return defaults


def resolve_model_config(db: Session, model_id: str, stage: str) -> dict[str, Any]:
    stage = str(stage or "").strip().lower()
    if stage not in ENGINE_STAGES:
        raise ApiError("invalid_request", f"unsupported stage {stage!r}", 400)

    card = repo.get_card(db, model_id)
    if card is None:
        raise ApiError("not_found", f"model {model_id} not found", 404)
    kinds = set(card.kinds or [])
    if card.kind:
        kinds.add(card.kind)
    if stage not in kinds:
        raise ApiError("invalid_request", f"model {model_id} is not registered for stage {stage}", 400)

    backend_row, backend_key, backend = _backend_of(db, stage, card.backend_name)
    provider = _provider_of(db, card.provider_id)
    schema: dict[str, Any] = dict(backend_row.param_schema or {}) if backend_row is not None else {}

    catalog_params = [_entry_json(entry) for entry in _catalog_entries(stage, backend)]
    by_key = {item["key"]: item for item in catalog_params}

    # 后端 schema 兜底补齐：即使目录暂时缺项，也要返回该模型全部可配置参数。
    for full_key, spec in schema.items():
        leaf = str(full_key).split(".", 1)[1] if "." in str(full_key) else str(full_key)
        key = f"{stage}.{leaf}"
        if key not in by_key and isinstance(spec, dict):
            by_key[key] = _synthetic_param(stage, backend, leaf, spec)

    backend_key_param = f"{stage}.backend"
    if backend_key_param not in by_key:
        by_key[backend_key_param] = {
            "key": backend_key_param,
            "stage": stage,
            "backend": None,
            "name": "backend",
            "type": "string",
            "default": None,
            "choices": [],
            "required": False,
            "effect": "startup",
            "exposure": "ops",
            "scope": "model",
            "impact": "pipeline",
            "changeCost": "restart",
            "risk": "切换模型后端需重建对应 stage handler",
            "what": "模型后端选择",
            "sourceRef": f"config.py:blocks.{stage}.backend",
        }

    params = [by_key[key] for key in sorted(by_key)]
    defaults = _resolve_defaults(stage, backend, card, provider, params, schema)
    from app.services import model_capability  # noqa: PLC0415

    caps = model_capability.capabilities_of(card)
    capability_defaults = model_capability.resolve_defaults(card, stage, params)
    for key, value in capability_defaults.items():
        if value is not None:
            defaults[key] = value if isinstance(value, str) else str(value)
    for param in params:
        key = param["key"]
        if key in defaults:
            param["default"] = defaults[key]
    return {
        "modelId": card.model_id,
        "stage": stage,
        "backend": backend,
        "backendName": backend_key,
        "providerId": card.provider_id,
        "capabilities": caps,
        "params": params,
        "defaults": defaults,
    }
