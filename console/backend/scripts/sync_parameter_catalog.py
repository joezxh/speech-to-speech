"""从最新代码同步参数目录（parameters 段）。

真源：
- 模型后端参数：`speech_to_speech.backend_registry` 注册表反射出的 dataclass schema；
- 非模型参数与 console_parameters：保留现有目录人工整理结果（仅做存在性/分类校正）。

用法（在仓库根目录执行）：
    .venv/Scripts/python.exe console/backend/scripts/sync_parameter_catalog.py
    .venv/Scripts/python.exe console/backend/scripts/sync_parameter_catalog.py --check

`--check` 只校验不落盘；发现目录与代码不一致返回非零。
"""

from __future__ import annotations

import argparse
import copy
import inspect
import json
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any

import yaml

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parents[1]
SRC = REPO / "src"
# 2026-12-22：平台 schema 种子迁移到 console 自有的 seed_data 目录。
# docs/scene 下的同名 parameter-catalog 文档改由独立文档数据集渲染，本脚本不再读写该文件。
CATALOG_PATH = BACKEND / "app" / "seed_data" / "parameter-catalog.yaml"
SNAPSHOT_PATH = BACKEND / "app" / "seed_data" / "parameter_catalog.json"
SQL_SCRIPT = BACKEND / "scripts" / "generate_catalog_seed_sql.py"

if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

# 旧目录/控制台标签 → 代码注册表 backend 名。
BACKEND_ALIASES: dict[str, str] = {
    "openai_compatible": "openai",
    "voxcpm2": "voxcpm",
}

ENGINE_STAGES = ("stt", "llm", "tts", "vad")
STAGE_ORDER = ["client", "deploy", "env", "llm", "runtime", "server", "stt", "tts", "vad"]
SCOPE_BY_STAGE = {
    "llm": "model",
    "stt": "model",
    "tts": "model",
    "vad": "model",
    "runtime": "pipeline",
    "server": "service",
}
VALID_IMPACTS = {"session", "pipeline", "platform", "container", "process"}
SECRET_HINTS = ("api_key", "apikey", "secret", "password")
CONNECTION_HINTS = ("model_name", "base_url", "baseurl", "api_base", "endpoint", "backend", "model")
COMMON_HINTS = (
    "device", "dtype", "language", "voice", "speed", "sample_rate", "timeout",
    "blocksize", "prompt", "instruct", "temperature", "max_new_tokens", "top_p",
)


def canonical_backend(value: str | None) -> str | None:
    if not value:
        return value
    return BACKEND_ALIASES.get(value, value)


def canonical_scope(stage: str) -> str:
    return SCOPE_BY_STAGE.get(stage, "global")


def _type_of(schema_type: str) -> str:
    mapping = {
        "number": "float",
        "int": "integer",
        "bool": "boolean",
        "any": "string",
    }
    return mapping.get(str(schema_type or "string").lower(), str(schema_type or "string").lower())


def _exposure_for(name: str, existing: dict[str, Any] | None) -> str:
    if existing and existing.get("exposure") in {"basic", "advanced", "expert", "ops"}:
        return str(existing["exposure"])
    low = name.lower()
    if any(hint in low for hint in SECRET_HINTS) or low == "token" or low.endswith("_token"):
        return "ops"
    if any(hint in low for hint in CONNECTION_HINTS):
        return "advanced"
    if any(hint in low for hint in COMMON_HINTS):
        return "advanced"
    return "expert"


def _impact_for(stage: str, name: str, existing: dict[str, Any] | None) -> str:
    if existing and existing.get("impact") in VALID_IMPACTS:
        return str(existing["impact"])
    low = name.lower()
    if stage in {"deploy", "env"}:
        return "container"
    if stage in {"runtime", "server"}:
        return "process"
    if any(hint in low for hint in ("language", "voice", "prompt", "instruct", "persona")):
        return "session"
    return "pipeline"


def _effect_for(existing: dict[str, Any] | None) -> str:
    if existing and existing.get("effect") in {"startup", "hot", "both"}:
        return str(existing["effect"])
    return "startup"


def _source_ref_for(config_type: type, field: str) -> str:
    try:
        path = Path(inspect.getsourcefile(config_type) or "")
        rel = path.relative_to(REPO).as_posix()
    except Exception:
        rel = f"src/speech_to_speech/{config_type.__module__.replace('.', '/')}.py"
    return f"{rel}:{config_type.__name__}.{field}"


# 2026-12-22 参数名通用化：STT/TTS 共享字段带 stage 前缀（stt_model_name 等），
# catalog 展示名去前缀（stt.model_name）；与 console/backend/app/services/
# layout_service.py 的 DISPLAY_NAME_FIELDS 保持一致（同一张表的两个方向）。
_DISPLAY_BY_FIELD: dict[str, dict[str, str]] = {
    "stt": {
        "stt_model_name": "model_name",
        "stt_device": "device",
        "stt_language": "language",
        "stt_base_url": "base_url",
        "stt_api_key": "api_key",
    },
    "tts": {
        "tts_model_name": "model_name",
        "tts_device": "device",
        "tts_language": "language",
        "tts_base_url": "base_url",
        "tts_api_key": "api_key",
    },
}


def _display_name(stage: str, leaf: str) -> str:
    """引擎字段名 → catalog 展示名；无映射时原样返回。"""
    return _DISPLAY_BY_FIELD.get(stage, {}).get(leaf, leaf)


def _backend_meta() -> list[dict[str, Any]]:
    from speech_to_speech.backend_registry import (
        LLM_BACKENDS,
        STT_BACKENDS,
        TTS_BACKENDS,
        VAD_BACKENDS,
    )
    from speech_to_speech.pipeline.spec.model_cards import param_schema_for

    registries = {
        "stt": STT_BACKENDS,
        "llm": LLM_BACKENDS,
        "tts": TTS_BACKENDS,
        "vad": VAD_BACKENDS,
    }
    out: list[dict[str, Any]] = []
    for stage, registry in registries.items():
        for name, spec in registry.items():
            prefix = spec.config_prefix or name
            schema = param_schema_for(spec.config_type, prefix=prefix)
            for full_key, item in schema.items():
                leaf = full_key.split(".", 1)[1] if "." in full_key else full_key
                out.append(
                    {
                        "stage": stage,
                        "backend": canonical_backend(name),
                        "name": _display_name(stage, leaf),
                        "schema": item,
                        "source_ref": _source_ref_for(spec.config_type, leaf),
                    }
                )
    return out


def _entry_from_schema(
    item: dict[str, Any], existing: dict[str, Any] | None
) -> dict[str, Any]:
    stage = item["stage"]
    backend = item["backend"]
    name = item["name"]
    schema = item["schema"]
    source_ref = item["source_ref"]
    help_text = str(schema.get("help") or "").strip()
    entry: dict[str, Any] = {
        "stage": stage,
        "backend": backend,
        "name": name,
        "type": _type_of(str(schema.get("type") or "string")),
        "default": schema.get("default"),
        "choices": list(schema.get("choices") or []),
        "required": bool((existing or {}).get("required", False)),
        "source_priority": list((existing or {}).get("source_priority") or ["yaml", "env", "default"]),
        "effect": _effect_for(existing),
        "exposure": _exposure_for(name, existing),
        "impact": _impact_for(stage, name, existing),
        "change_cost": str((existing or {}).get("change_cost") or "restart"),
        "risk": str((existing or {}).get("risk") or help_text or f"{name} 后端参数，默认 {schema.get('default')!r}"),
        "source_ref": source_ref,
        "what": str((existing or {}).get("what") or help_text or f"{stage} 后端参数 {name}")[:255],
        "scope": canonical_scope(stage),
        "anchor": source_ref,
    }
    if (existing or {}).get("product_baseline") is not None:
        entry["product_baseline"] = copy.deepcopy(existing["product_baseline"])
    return entry


def build_catalog(existing: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    old_params: list[dict[str, Any]] = list(existing.get("parameters") or [])
    old_console: list[dict[str, Any]] = list(existing.get("console_parameters") or [])

    # 旧条目索引：按归一 backend + name 以及 shared（backend=None）。
    by_backend: dict[tuple[str, str, str], dict[str, Any]] = {}
    by_shared: dict[tuple[str, str], dict[str, Any]] = {}
    for item in old_params:
        stage = str(item.get("stage") or "")
        name = str(item.get("name") or "")
        backend = canonical_backend(item.get("backend"))
        # 2026-12-22 参数名通用化：旧目录条目的 name 是引擎字段名（含 stage 前缀），
        # 按新展示名索引才能继承 exposure/impact/effect 等人工整理结果。
        name = _display_name(stage, name)
        if backend is None:
            by_shared.setdefault((stage, name), item)
        else:
            by_backend.setdefault((stage, backend, name), item)

    items = _backend_meta()
    produced: dict[tuple[str, str | None, str], dict[str, Any]] = {}

    # 1) 引擎后端参数（代码 schema 全量覆盖）。
    for item in items:
        key = (item["stage"], item["backend"], item["name"])
        existing_item = by_backend.get(key) or by_shared.get((item["stage"], item["name"]))
        produced[key] = _entry_from_schema(item, existing_item)

    # 2) 保留非后端参数（shared 引擎参数、runtime/server/client/env/deploy）。
    for item in old_params:
        stage = str(item.get("stage") or "")
        name = str(item.get("name") or "")
        backend = canonical_backend(item.get("backend"))
        if backend is not None and stage in ENGINE_STAGES:
            # 后端专属条目已在 schema 全量覆盖里重建；未匹配 schema 的旧字段视为废弃。
            continue
        if stage in ENGINE_STAGES and backend is None:
            key = (stage, None, name)
            if key in produced:
                continue
            kept = copy.deepcopy(item)
            kept["scope"] = canonical_scope(stage)
            produced[key] = kept
            continue
        key = (stage, backend, name)
        if key in produced:
            continue
        kept = copy.deepcopy(item)
        kept["scope"] = canonical_scope(stage)
        produced[key] = kept

    # 3) 引擎 stage 的通用 backend 选择参数确保存在。
    backend_template = by_shared.get(("llm", "backend"))
    for stage in ENGINE_STAGES:
        key = (stage, None, "backend")
        if key in produced:
            continue
        template = copy.deepcopy(backend_template) if backend_template else {
            "type": "string",
            "default": None,
            "choices": [],
            "required": False,
            "source_priority": ["yaml", "default"],
            "effect": "startup",
            "exposure": "ops",
            "impact": "pipeline",
            "change_cost": "restart",
            "risk": "切换模型后端需重建对应 stage handler",
            "what": "模型后端选择",
        }
        template.update(
            {
                "stage": stage,
                "backend": None,
                "name": "backend",
                "scope": canonical_scope(stage),
                "source_ref": f"config.py:blocks.{stage}.backend",
                "anchor": f"config.py:blocks.{stage}.backend",
            }
        )
        produced[key] = template

    def sort_key(entry: dict[str, Any]) -> tuple[int, str, str]:
        stage = str(entry.get("stage") or "")
        order = STAGE_ORDER.index(stage) if stage in STAGE_ORDER else len(STAGE_ORDER)
        return (order, str(entry.get("backend") or ""), str(entry.get("name") or ""))

    # 同一 (stage, name) 在不同后端间共享产品基线：旧目录只在部分后端条目上标注过，
    # 补齐到所有同名变体，避免按 key 索引时因后端顺序不同而丢失 product_baseline。
    baseline_map: dict[tuple[str, str], Any] = {}
    for item in old_params:
        stage = str(item.get("stage") or "")
        name = str(item.get("name") or "")
        if item.get("product_baseline") is not None:
            baseline_map.setdefault((stage, name), item["product_baseline"])
    for entry in produced.values():
        key = (str(entry.get("stage") or ""), str(entry.get("name") or ""))
        if entry.get("product_baseline") is None and key in baseline_map:
            entry["product_baseline"] = copy.deepcopy(baseline_map[key])

    new_params = sorted(produced.values(), key=sort_key)

    # 记录被清理的旧后端条目自然键，供数据库软删使用。
    kept_keys = {(e["stage"], e.get("backend"), e["name"]) for e in new_params}
    removed: list[dict[str, Any]] = []
    for item in old_params:
        stage = str(item.get("stage") or "")
        original_backend = item.get("backend")
        backend = canonical_backend(original_backend)
        name = _display_name(stage, str(item.get("name") or ""))
        key = (stage, backend, name)
        if backend is not None and stage in ENGINE_STAGES:
            # 历史别名后端（openai_compatible / voxcpm2）已被规范后端取代，软删旧行。
            if original_backend != backend:
                removed.append({"stage": stage, "backend": original_backend, "name": name})
            elif key not in kept_keys:
                removed.append({"stage": stage, "backend": backend, "name": name})

    commit = ""
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=REPO, text=True
        ).strip()
    except Exception:
        commit = str(existing.get("generated_from") or "unknown").split("@")[-1]
    document = {
        "schema": existing.get("schema") or "s2s-parameter-catalog-v1",
        "generated_from": f"speech-to-speech-src@{commit}",
        "generated_at": date.today().isoformat(),
        "parameters": new_params,
        "console_parameters": old_console,
    }
    return document, removed


def _write_outputs(document: dict[str, Any], removed: list[dict[str, Any]]) -> None:
    CATALOG_PATH.write_text(
        yaml.safe_dump(document, allow_unicode=True, sort_keys=False, width=120),
        encoding="utf-8",
    )
    SNAPSHOT_PATH.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT_PATH.write_text(
        json.dumps(
            {
                "parameters": document["parameters"],
                "console_parameters": document["console_parameters"],
                "removed": removed,
                "generated_from": document["generated_from"],
                "generated_at": document["generated_at"],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    subprocess.run([sys.executable, str(SQL_SCRIPT)], cwd=REPO, check=True)


def apply_db(document: dict[str, Any], removed: list[dict[str, Any]]) -> None:
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    import os

    os.environ.setdefault("JWT_SECRET_KEY", "catalog-sync-placeholder-32bytes-key")
    from app.db.database import SessionLocal
    from app.models.meta_catalog import MetaCatalogConsoleEntry, MetaCatalogEntry
    from app.services import catalog_service
    from app.services.meta_catalog_seed import scalar_text
    from app.config import _schema

    with SessionLocal() as session:
        for item in document["parameters"]:
            row = (
                session.query(MetaCatalogEntry)
                .filter(
                    MetaCatalogEntry.stage == item["stage"],
                    MetaCatalogEntry.backend == item.get("backend"),
                    MetaCatalogEntry.name == item["name"],
                    MetaCatalogEntry.is_deleted.is_(False),
                )
                .first()
            )
            values = {
                "catalog_version": document["schema"],
                "param_type": item["type"],
                "default_value": scalar_text(item.get("default")),
                "choices_json": list(item.get("choices") or []),
                "is_required": bool(item.get("required", False)),
                "source_priority": list(item.get("source_priority") or []),
                "effect": item.get("effect") or "startup",
                "exposure": item.get("exposure") or "expert",
                "impact": item.get("impact") or "",
                "change_cost": item.get("change_cost") or "",
                "risk": item.get("risk") or "",
                "source_ref": item.get("source_ref") or "",
                "what": item.get("what") or "",
                "scope": item.get("scope") or "",
                "product_baseline": item.get("product_baseline"),
                "anchor": item.get("anchor") or "",
                "generated_from": document["generated_from"],
                "generated_at": document["generated_at"],
            }
            if row is None:
                row = MetaCatalogEntry(stage=item["stage"], backend=item.get("backend"), name=item["name"])
                session.add(row)
            for key, value in values.items():
                setattr(row, key, value)
        for item in document["console_parameters"]:
            row = (
                session.query(MetaCatalogConsoleEntry)
                .filter(
                    MetaCatalogConsoleEntry.stage == item["stage"],
                    MetaCatalogConsoleEntry.name == item["name"],
                    MetaCatalogConsoleEntry.is_deleted.is_(False),
                )
                .first()
            )
            values = {
                "catalog_version": document["schema"],
                "env_name": str(item.get("env") or item["name"].upper()),
                "param_type": item.get("type") or "string",
                "choices_json": list(item.get("choices") or []),
                "minimum": item.get("minimum"),
                "maximum": item.get("maximum"),
                "is_required": bool(item.get("required", False)),
                "source_priority": list(item.get("source_priority") or []),
                "effect": item.get("effect") or "hot",
                "exposure": item.get("exposure") or "basic",
                "impact": item.get("impact") or "",
                "change_cost": item.get("change_cost") or "",
                "risk": item.get("risk") or "",
                "source_ref": item.get("source_ref") or "",
                "what": item.get("what") or "",
            }
            if row is None:
                row = MetaCatalogConsoleEntry(stage=item["stage"], name=item["name"])
                session.add(row)
            for key, value in values.items():
                setattr(row, key, value)
        for item in removed:
            row = (
                session.query(MetaCatalogEntry)
                .filter(
                    MetaCatalogEntry.stage == item["stage"],
                    MetaCatalogEntry.backend == item.get("backend"),
                    MetaCatalogEntry.name == item["name"],
                    MetaCatalogEntry.is_deleted.is_(False),
                )
                .first()
            )
            if row is not None:
                row.is_deleted = True
                row.deleted_at = __import__("datetime").datetime.now(__import__("datetime").UTC)
        session.commit()
    catalog_service.invalidate()
    _schema.invalidate()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="只检查是否与代码一致，不写文件")
    parser.add_argument("--apply-db", action="store_true", help="同步写入 console 数据库")
    args = parser.parse_args(argv)

    existing = yaml.safe_load(CATALOG_PATH.read_text(encoding="utf-8")) or {}
    document, removed = build_catalog(existing)

    # 忽略 generated_at / generated_from 差异做一致性比较。
    def normalized(doc: dict[str, Any]) -> dict[str, Any]:
        return {
            "schema": doc.get("schema"),
            "parameters": doc.get("parameters"),
            "console_parameters": doc.get("console_parameters"),
        }

    if args.check:
        if normalized(existing) != normalized(document):
            print("[DRIFT] parameter-catalog.yaml 与最新代码不一致，请运行同步脚本", file=sys.stderr)
            return 1
        print(f"[OK] 参数目录与代码一致：{len(document['parameters'])} 条 parameters")
        return 0

    _write_outputs(document, removed)
    print(
        f"[OK] 已同步参数目录：{len(document['parameters'])} 条 parameters，"
        f"清理 {len(removed)} 条旧后端条目"
    )
    if args.apply_db:
        apply_db(document, removed)
        print("[OK] 已同步写入数据库")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
