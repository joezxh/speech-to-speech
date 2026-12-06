"""导出 speech-to-speech 参数元数据为 JSON schema。

单一真源：``arguments_classes/`` 下各 dataclass 的 ``field(metadata={...})`` 注解。
本脚本只读，不修改任何源代码，不导入 runtime handler。

用法：
    python scripts/export_param_schema.py                    # 写到 param_schema.json
    python scripts/export_param_schema.py --output path.json # 指定输出
    python scripts/export_param_schema.py --check            # 对比现有文件，不一致时退出 1
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import MISSING, fields, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, get_args, get_origin, get_type_hints, Literal, Union


REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))
DEFAULT_OUTPUT = REPO_ROOT / "param_schema.json"


def _is_env_placeholder(value: Any) -> bool:
    """Reserved for future use; config.py 用 {env: NAME} 标量引用。"""
    return isinstance(value, dict) and set(value) == {"env"}


# ---- 类型序列化 ----

def _type_name(tp: Any) -> str:
    """把 Python 类型转成 JSON-friendly 类型名。"""
    origin = get_origin(tp)
    args = get_args(tp)

    if origin is Union:
        # Optional[X] -> "X" 或 "X|null"
        non_null = [a for a in args if a is not type(None)]
        if len(non_null) == 1:
            return _type_name(non_null[0])
        return " | ".join(_type_name(a) for a in non_null)

    if origin is Literal:
        # Literal[1, 2, 3] -> 用 choices 表达，type 取第一个值的类型
        if args:
            return type(args[0]).__name__
        return "any"

    if origin in (list, tuple):
        inner = _type_name(args[0]) if args else "any"
        return f"list[{inner}]"

    if origin is dict:
        return "object"

    # 直接类型
    if tp is str:
        return "str"
    if tp is bool:
        return "bool"
    if tp is int:
        return "int"
    if tp is float:
        return "float"
    if tp is type(None):
        return "null"
    if tp is Any:
        return "any"
    # 有 __name__ 就用
    return getattr(tp, "__name__", str(tp))


def _choices_from_type(tp: Any) -> list[Any] | None:
    """从 Literal 类型提取 choices。"""
    if get_origin(tp) is Literal:
        return list(get_args(tp))
    return None


# ---- dataclass 遍历 ----

def _serialize_field(field_obj: Any, hints: dict[str, Any]) -> dict[str, Any]:
    """把一个 dataclass field 转成我们的 param 条目。

    metadata 里已有的字段原样保留 + 标准化；缺失时给默认值。
    """
    meta = dict(field_obj.metadata or {})
    tp = hints.get(field_obj.name, Any)

    # 类型
    result: dict[str, Any] = {
        "python_name": field_obj.name,
        "type": _type_name(tp),
    }

    # 默认值 —— dataclass field 自己的 default/default_factory
    if field_obj.default is not MISSING:
        result["default"] = _jsonable(field_obj.default)
    elif field_obj.default_factory is not MISSING:
        result["default"] = _jsonable(field_obj.default_factory())
    else:
        result["default"] = None
        result["required"] = True

    # metadata 里的 choices 优先，没写再从 Literal 类型推断
    if "choices" in meta:
        result["choices"] = _jsonable(meta["choices"])
    else:
        inferred = _choices_from_type(tp)
        if inferred is not None:
            result["choices"] = inferred

    # metadata 里的其他标准化字段 —— 全部透传
    standard_keys = [
        "help", "min", "max", "default",
        # 生效机制
        "hot_reloadable", "apply_target", "scope",
        # 分类
        "category", "sub_category",
        # 场景
        "scenes", "added_in", "deprecated", "deprecated_reason",
        # 验证与 UI
        "env_override", "ui_hints",
        # 消费端
        "consumers", "notes",
    ]
    for key in standard_keys:
        if key in meta:
            result[key] = _jsonable(meta[key])

    # 未标注的 P0 新字段给安全默认值（向后兼容）
    result.setdefault("hot_reloadable", False)
    result.setdefault("apply_target", "restart")
    result.setdefault("scope", "per-unit")
    result.setdefault("ui_hints", {"widget": "input", "advanced": False})

    return result


def _jsonable(value: Any) -> Any:
    """把任意值转成 JSON-safe 形式。"""
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    if isinstance(value, list):
        return [_jsonable(v) for v in value]
    if isinstance(value, tuple):
        return [_jsonable(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    # 其他：转字符串
    return repr(value)


# ---- 各参数来源 ----

def _collect_backend_params(kind: str, registry: dict[str, Any]) -> list[dict[str, Any]]:
    """遍历一个 BackendKind registry，收集所有 backend 的字段。"""
    from speech_to_speech.backend_registry import EmptyBackendArguments

    params: list[dict[str, Any]] = []
    for backend_name, spec in registry.items():
        config_type = spec.config_type
        if config_type is EmptyBackendArguments:
            continue
        if not is_dataclass(config_type):
            continue

        prefix = spec.config_prefix
        hints = get_type_hints(config_type)
        category = kind  # stt/llm/tts/vad

        for f in fields(config_type):
            entry = _serialize_field(f, hints)

            # 构建 dotted path 和 key
            if prefix and f.name.startswith(prefix + "_"):
                clean_name = f.name[len(prefix) + 1 :]
            else:
                clean_name = f.name
            dotted_path = f"{kind}.{backend_name}.{clean_name}"

            entry.update({
                "key": dotted_path,  # dotted_path 全局唯一
                "dotted_path": dotted_path,
                "backend": backend_name,
                "stage": kind,
                "config_prefix": prefix,
                "python_field": f.name,
                "category": entry.get("category") or category,
                "sub_category": entry.get("sub_category") or "backend-specific",
                "is_backend_selector": False,
            })
            params.append(entry)

    return params


def _collect_vad_params() -> list[dict[str, Any]]:
    """VAD 不走 BackendSpec，单独从 VADHandlerArguments 收集。

    VAD settings 参数不带 backend 名（silero 和 firered 共用同一套），
    只有 vad backend selector 单独标记。
    """
    from speech_to_speech.arguments_classes.vad_arguments import VADHandlerArguments

    hints = get_type_hints(VADHandlerArguments)
    params: list[dict[str, Any]] = []

    for f in fields(VADHandlerArguments):
        entry = _serialize_field(f, hints)
        is_selector = f.name == "vad"
        # VAD settings 不带 backend；selector 单独标记
        dotted_path = f"vad.{f.name}" if not is_selector else "vad.__selector__"

        entry.update({
            "key": dotted_path,
            "dotted_path": dotted_path,
            "backend": None,
            "stage": "vad",
            "config_prefix": None,
            "python_field": f.name,
            "category": "vad",
            "sub_category": "backend-selector" if is_selector else "backend-specific",
            "is_backend_selector": is_selector,
        })
        params.append(entry)

    return params


def _collect_pipeline_and_runtime_params() -> list[dict[str, Any]]:
    """Pipeline 级和 Runtime 级参数。

    Pipeline 级来自 ModuleArguments（按 config._MODULE_PIPELINE 白名单）。
    Runtime 级来自 RealtimeServerArguments（server 段）。
    另外把 _MODULE_PROCESS（log_level/torch_num_threads 等）也收进来。
    """
    from speech_to_speech.config import _MODULE_PIPELINE, _MODULE_PROCESS
    from speech_to_speech.arguments_classes.module_arguments import ModuleArguments
    from speech_to_speech.arguments_classes.realtime_server_arguments import RealtimeServerArguments

    params: list[dict[str, Any]] = []

    # Pipeline options + module process 共享 ModuleArguments
    all_module_fields = set(_MODULE_PIPELINE) | set(_MODULE_PROCESS)
    hints_module = get_type_hints(ModuleArguments)
    for f in fields(ModuleArguments):
        if f.name not in all_module_fields:
            continue
        entry = _serialize_field(f, hints_module)
        is_process = f.name in _MODULE_PROCESS
        category = "runtime" if is_process else "pipeline"
        entry.update({
            "key": f"{'runtime' if is_process else 'pipeline'}.{f.name}",
            "dotted_path": f"{'runtime' if is_process else 'pipeline'}.{f.name}",
            "backend": None,
            "stage": "pipeline",
            "python_field": f.name,
            "category": category,
            "sub_category": "process" if is_process else "options",
            "is_backend_selector": f.name in ("stt", "llm_backend", "tts"),
        })
        params.append(entry)

    # Runtime server
    hints_server = get_type_hints(RealtimeServerArguments)
    for f in fields(RealtimeServerArguments):
        entry = _serialize_field(f, hints_server)
        entry.update({
            "key": f"runtime.server.{f.name}",
            "dotted_path": f"runtime.server.{f.name}",
            "backend": None,
            "stage": "runtime",
            "python_field": f.name,
            "category": "runtime",
            "sub_category": "server",
        })
        params.append(entry)

    return params


def _build_indexes(params: list[dict[str, Any]]) -> dict[str, Any]:
    """构建 grouped_by_category / hot_reloadable_index / by_backend 索引。"""
    grouped: dict[str, list[str]] = {}
    hot_index: list[str] = []
    by_backend: dict[str, list[str]] = {}

    for p in params:
        grouped.setdefault(p["category"], []).append(p["key"])
        if p.get("hot_reloadable"):
            hot_index.append(p["key"])
        if p.get("backend"):
            by_backend.setdefault(p["backend"], []).append(p["key"])

    return {
        "grouped_by_category": {k: sorted(v) for k, v in grouped.items()},
        "hot_reloadable_index": sorted(hot_index),
        "by_backend": {k: sorted(v) for k, v in by_backend.items()},
    }


def build_schema() -> dict[str, Any]:
    """收集所有 backend arguments，组装完整 JSON schema。"""
    from speech_to_speech.backend_registry import LLM_BACKENDS, STT_BACKENDS, TTS_BACKENDS

    all_params: list[dict[str, Any]] = []

    # STT / LLM / TTS
    all_params.extend(_collect_backend_params("stt", STT_BACKENDS))
    all_params.extend(_collect_backend_params("llm", LLM_BACKENDS))
    all_params.extend(_collect_backend_params("tts", TTS_BACKENDS))
    # VAD
    all_params.extend(_collect_vad_params())
    # Pipeline + Runtime
    all_params.extend(_collect_pipeline_and_runtime_params())

    # 按 key 排一下
    all_params.sort(key=lambda p: p["key"])

    indexes = _build_indexes(all_params)

    return {
        "schema_version": 2,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": [
            "src/speech_to_speech/arguments_classes/*.py",
            "src/speech_to_speech/backend_registry.py",
            "src/speech_to_speech/config.py",
        ],
        "total_parameters": len(all_params),
        "total_hot_reloadable": len(indexes["hot_reloadable_index"]),
        "parameters": all_params,
        **indexes,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="输出 JSON 文件路径")
    parser.add_argument("--check", action="store_true", help="对比现有文件，不一致时退出码 1")
    args = parser.parse_args()

    schema = build_schema()
    new_text = json.dumps(schema, indent=2, ensure_ascii=False) + "\n"

    if args.check:
        target = args.output
        if not target.is_file():
            print(f"[param_schema] --check: {target} 不存在，需要生成。", file=sys.stderr)
            print("  请先运行: python scripts/export_param_schema.py", file=sys.stderr)
            return 1
        existing = target.read_text(encoding="utf-8")
        # generated_at 每次都变，比较时忽略
        def strip_gen(text: str) -> str:
            import re
            return re.sub(r'"generated_at": "[^"]*",', '"generated_at": "<IGNORED>",', text)

        if strip_gen(existing) == strip_gen(new_text):
            print(f"[param_schema] --check OK: {target} 与当前源代码一致。")
            return 0
        print(f"[param_schema] --check FAIL: {target} 与当前源代码不一致。", file=sys.stderr)
        print("  请运行: python scripts/export_param_schema.py 重新生成。", file=sys.stderr)
        return 1

    args.output.write_text(new_text, encoding="utf-8")
    print(f"[param_schema] 已生成 {len(schema['parameters'])} 个参数 → {args.output}")
    print(f"  可热更新: {schema['total_hot_reloadable']}")
    print(f"  分类: {list(schema['grouped_by_category'].keys())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
