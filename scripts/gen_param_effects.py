"""生成 src/speech_to_speech/agent/param_effects.py：参数生效方式与值域校验的运行时真源。

输入：
- docs/scene/parameter-catalog.yaml（v3，149 条，effect 字段为单一真源）
- src/speech_to_speech/backend_registry.py 各 stage 的 dataclass metadata
  （hot_reloadable / min / max / choices —— 校验数据）

产出（纯 dict 常量，运行时零解析开销，agent 与 pipeline 同包 import）：
- PARAM_EFFECTS：catalog 键 → effect（hot/restart/container）
- FIELD_SPECS：stage（llm/stt/tts/vad）→ 引擎字段名 → {type, choices, min, max}
- validate_stage_patch()：P0 patch / hot 桶发送前的防御性值域校验
- 跨后端一致性校对：同 stage 同字段 type/choices/min/max 不一致 → 报错退出

用法：python scripts/gen_param_effects.py
"""
from __future__ import annotations

import sys
from dataclasses import fields, is_dataclass
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from speech_to_speech.backend_registry import (  # noqa: E402
    LLM_BACKENDS,
    STT_BACKENDS,
    TTS_BACKENDS,
    VAD_BACKENDS,
)

CATALOG = ROOT / "docs" / "scene" / "parameter-catalog.yaml"
OUTPUT = ROOT / "src" / "speech_to_speech" / "agent" / "param_effects.py"

VALID_EFFECTS = ("hot", "restart", "container")
HANDLER_STAGES = {"llm": LLM_BACKENDS, "stt": STT_BACKENDS, "tts": TTS_BACKENDS, "vad": VAD_BACKENDS}


def _spec_of(value: Any) -> str:
    """dataclass 字段类型 → 简单校验类型名（校验失败拒绝时给可读理由）。"""
    if value is bool:
        return "bool"
    if value is int:
        return "int"
    if value is float:
        return "float"
    if value is str:
        return "string"
    return "any"


def _hint_type(hint: Any) -> str:
    # Optional[str] 等包装：取首个非 None 实参
    origin = getattr(hint, "__origin__", None)
    args = getattr(hint, "__args__", ())
    if origin is not None and args:
        for arg in args:
            if arg is not type(None):
                return _spec_of(arg)
    return _spec_of(hint)


def collect_stage_specs() -> tuple[dict[str, dict[str, dict[str, Any]]], dict[str, dict[str, dict[str, dict[str, Any]]]]]:
    """两级校验数据：

    - stage 级：字段 → {type, hot}（跨后端公共，type 具体优先于 any，
      两个具体类型不同才报错）——agent 发送前 / 端点拿到 handler 前使用。
    - per-backend 级：backend → 字段 → {choices, min, max}（完整保留各后端
      差异：qwen3 的 device 支持 mlx、kitten 仅 cpu 等）——P0 patch 端点
      在知道 handler 所属后端后精确校验。
    """
    stage_types: dict[str, dict[str, dict[str, Any]]] = {}
    backend_specs: dict[str, dict[str, dict[str, dict[str, Any]]]] = {}
    for stage, registry in HANDLER_STAGES.items():
        types: dict[str, dict[str, Any]] = {}
        backends: dict[str, dict[str, dict[str, Any]]] = {}
        for name, spec in registry.items():
            config_type = spec.config_type
            if not is_dataclass(config_type):
                continue
            backend_fields: dict[str, dict[str, Any]] = {}
            for f in fields(config_type):
                meta = f.metadata or {}
                hint_type = _hint_type(f.type)
                existing = types.get(f.name)
                if existing is None:
                    types[f.name] = {"type": hint_type, "hot": meta.get("hot_reloadable") is True}
                else:
                    if existing["type"] == "any":
                        existing["type"] = hint_type
                    elif hint_type not in ("any", existing["type"]):
                        raise SystemExit(
                            f"ERROR: {stage}.{f.name} type conflict: {existing['type']} vs {hint_type} ({name})"
                        )
                    existing["hot"] = existing["hot"] or meta.get("hot_reloadable") is True
                backend_fields[f.name] = {
                    "choices": meta.get("choices"),
                    "min": meta.get("min"),
                    "max": meta.get("max"),
                }
            backends[name] = backend_fields
        stage_types[stage] = types
        backend_specs[stage] = backends
    return stage_types, backend_specs


def stage_of(catalog_key: str) -> tuple[str | None, str | None]:
    """blocks.{stage}.settings.{field} → (stage, field)；非 blocks 返回 (None, None)。"""
    parts = catalog_key.split(".")
    if len(parts) == 4 and parts[0] == "blocks" and parts[2] == "settings":
        return parts[1], parts[3]
    return None, None


def main() -> int:
    doc = yaml.safe_load(CATALOG.read_text(encoding="utf-8"))
    params: list[dict[str, Any]] = doc["parameters"]
    assert doc.get("schema") == "s2s-parameter-catalog-v3", (
        "catalog must be v3 (run scripts/_inject_catalog_v3.py first)"
    )

    effects: dict[str, str] = {}
    notes: dict[str, str] = {}
    for p in params:
        key = p["yaml_path"]
        effect = p.get("effect")
        if effect not in VALID_EFFECTS:
            print(f"ERROR: {key} has invalid effect {effect!r}")
            return 1
        effects[key] = effect
        if p.get("effect_note"):
            notes[key] = p["effect_note"]

    specs, backend_specs = collect_stage_specs()

    # blocks 段 hot 键必须能在 FIELD_SPECS 找到字段（有运行时校验能力）
    unreachable: list[str] = []
    for key, effect in effects.items():
        stage, field = stage_of(key)
        if effect == "hot":
            if stage is None or field is None:
                unreachable.append(f"{key}: not a blocks.settings key")
            elif field not in specs.get(stage, {}):
                unreachable.append(f"{key}: {stage}.{field} missing from dataclass metadata")
            elif not specs[stage][field]["hot"]:
                unreachable.append(f"{key}: {stage}.{field} metadata hot_reloadable=False")
    if unreachable:
        print("ERROR: hot keys without a runtime apply path:")
        print("\n".join(f"  - {u}" for u in unreachable))
        return 1

    stats = {"hot": 0, "restart": 0, "container": 0}
    for effect in effects.values():
        stats[effect] += 1
    covered = stats["hot"] + stats["restart"]

    lines = [
        '"""参数生效方式与值域校验真源（自动生成，勿手改）。',
        "",
        "由 scripts/gen_param_effects.py 从 docs/scene/parameter-catalog.yaml (v3) 与",
        "backend_registry dataclass metadata 生成。分类口径：",
        "- hot     进程内热更（P0 patch / handler.apply_config_update）",
        "- restart supervisor 重启重读 YAML 生效（自动重启）",
        "- container 需容器重建（import 期读 os.environ），不可自动生效",
        '"""',
        "",
        "from __future__ import annotations",
        "",
        "from typing import Any",
        "",
        f"CATALOG_SCHEMA = {doc['schema']!r}",
        f'COVERAGE: str = "{covered}/{len(effects)}"',
        f"PARAM_STATS = {stats!r}",
        "",
        "# catalog 键 → effect",
        "PARAM_EFFECTS: dict[str, str] = {",
    ]
    for key in sorted(effects):
        lines.append(f"    {key!r}: {effects[key]!r},")
    lines += [
        "}",
        "",
        "# catalog 键 → 生效方式备注（可选）",
        "PARAM_NOTES: dict[str, str] = {",
    ]
    for key in sorted(notes):
        lines.append(f"    {key!r}: {notes[key]!r},")
    lines += [
        "}",
        "",
        "# stage → 引擎字段名 → {type, hot}（stage 级公共校验索引）",
        "FIELD_SPECS: dict[str, dict[str, dict[str, Any]]] = {",
    ]
    for stage in sorted(specs):
        lines.append(f"    {stage!r}: {{")
        for field in sorted(specs[stage]):
            e = specs[stage][field]
            lines.append(
                f"        {field!r}: {{'type': {e['type']!r}, 'hot': {e['hot']!r}}},"
            )
        lines.append("    },")
    lines += [
        "}",
        "",
        "# stage → backend → 字段 → {choices, min, max}（per-backend 精确校验）",
        "BACKEND_FIELD_SPECS: dict[str, dict[str, dict[str, dict[str, Any]]]] = {",
    ]
    for stage in sorted(backend_specs):
        lines.append(f"    {stage!r}: {{")
        for backend in sorted(backend_specs[stage]):
            lines.append(f"        {backend!r}: {{")
            for field in sorted(backend_specs[stage][backend]):
                e = backend_specs[stage][backend][field]
                if e["choices"] is None and e["min"] is None and e["max"] is None:
                    continue
                lines.append(
                    f"            {field!r}: {{'choices': {e['choices']!r}, "
                    f"'min': {e['min']!r}, 'max': {e['max']!r}}},"
                )
            lines.append("        },")
        lines.append("    },")
    lines += [
        "}",
        "",
        "",
        "def effect_of(catalog_key: str) -> str | None:",
        '    """catalog 键（yaml_path 形态）→ effect；未知键返回 None。"""',
        "    return PARAM_EFFECTS.get(catalog_key)",
        "",
        "",
        "def split_catalog_key(catalog_key: str) -> tuple[str | None, str | None]:",
        '    """blocks.{stage}.settings.{field} → (stage, field)；否则 (None, None)。',
        "",
        "    注意：catalog blocks 段 settings 键末段就是引擎字段名",
        "    （stt_language / tts_model_name / model_name / thresh…），无需展示名映射。",
        '    """',
        "    parts = catalog_key.split('.')",
        "    if len(parts) == 4 and parts[0] == 'blocks' and parts[2] == 'settings':",
        "        return parts[1], parts[3]",
        "    return None, None",
        "",
        "",
        "def validate_stage_patch(stage: str, patch: dict[str, Any]) -> tuple[dict[str, Any], list[tuple[str, str]]]:",
        '    """stage 级防御校验：类型（FIELD_SPECS）。',
        "",
        "    返回 (合法键值, [(字段, 拒绝原因)])。未知字段放行——handler 侧白名单",
        "    （hot_reloadable metadata）兜底拒绝；已知字段校验类型。",
        "    choices/min/max 的 per-backend 精确校验见 validate_backend_patch。",
        '    """',
        "    specs = FIELD_SPECS.get(stage) or {}",
        "    ok: dict[str, Any] = {}",
        "    rejected: list[tuple[str, str]] = []",
        "    for key, value in patch.items():",
        "        spec = specs.get(key)",
        "        if spec is None:",
        "            ok[key] = value",
        "            continue",
        "        kind = spec['type']",
        "        if kind == 'bool' and not isinstance(value, bool):",
        "            rejected.append((key, f'expected bool, got {type(value).__name__}'))",
        "            continue",
        "        if kind in ('int', 'float'):",
        "            if isinstance(value, bool) or not isinstance(value, (int, float)):",
        "                rejected.append((key, f'expected number, got {type(value).__name__}'))",
        "                continue",
        "        if kind == 'string' and not isinstance(value, str):",
        "            rejected.append((key, f'expected string, got {type(value).__name__}'))",
        "            continue",
        "        ok[key] = value",
        "    return ok, rejected",
        "",
        "",
        "def validate_backend_patch(stage: str, backend: str, patch: dict[str, Any]) -> tuple[dict[str, Any], list[tuple[str, str]]]:",
        '    """per-backend 精确校验：choices / min / max（BACKEND_FIELD_SPECS）。',
        "",
        "    在知道 handler 所属后端后调用（P0 patch 端点）；类型校验先走",
        "    validate_stage_patch。未知后端/字段放行（交由 handler 白名单兜底）。",
        '    """',
        "    ok, rejected = validate_stage_patch(stage, patch)",
        "    specs = (BACKEND_FIELD_SPECS.get(stage) or {}).get(backend) or {}",
        "    final: dict[str, Any] = {}",
        "    for key, value in ok.items():",
        "        spec = specs.get(key)",
        "        if spec is None:",
        "            final[key] = value",
        "            continue",
        "        lo, hi, choices = spec['min'], spec['max'], spec['choices']",
        "        if isinstance(value, (int, float)) and not isinstance(value, bool):",
        "            if lo is not None and value < lo:",
        "                rejected.append((key, f'{value} < min {lo}'))",
        "                continue",
        "            if hi is not None and value > hi:",
        "                rejected.append((key, f'{value} > max {hi}'))",
        "                continue",
        "        if choices and value not in choices:",
        "            rejected.append((key, f'{value!r} not in choices {list(choices)[:8]}'))",
        "            continue",
        "        final[key] = value",
        "    return final, rejected",
        "",
    ]

    OUTPUT.write_text("\n".join(lines), encoding="utf-8", newline="\n")

    # console 侧投影：hot catalog 键清单（console 容器无 engine 代码，独立常量文件）。
    hot_keys = sorted(key for key, effect in effects.items() if effect == "hot")
    console_lines = [
        '"""catalog hot 参数键清单（自动生成，勿手改）。',
        "",
        f"由 scripts/gen_param_effects.py 从 {CATALOG.name} (v3) 生成，与",
        "engine 侧 src/speech_to_speech/agent/param_effects.py 同源。仅 hot 类键——",
        "console 参数级热更白名单（hot_update_service.params 通道）。",
        '"""',
        "",
        "",
        "HOT_PARAM_KEYS = frozenset({",
    ]
    for key in hot_keys:
        console_lines.append(f"    {key!r},")
    console_lines += ["})", ""]
    console_out = ROOT / "console" / "backend" / "app" / "services" / "param_effect_keys.py"
    console_out.write_text("\n".join(console_lines), encoding="utf-8", newline="\n")

    print(f"written {OUTPUT} ({len(effects)} params, stats={stats}, coverage={covered}/{len(effects)})")
    print(f"written {console_out} ({len(hot_keys)} hot keys)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
