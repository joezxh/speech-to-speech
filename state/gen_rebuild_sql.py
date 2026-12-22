"""生成参数数据清理重建 SQL（mdl_parameter_catalog + cfg_machine_value/draft）。

真源：
- docs/scene/parameter-catalog.yaml（s2s-parameter-catalog-v2，149 条）——键与 scope
- config/local/prod.yaml ——param_type / default_value 的实际值与类型
- console/backend/scripts/sync_parameter_catalog.py 的同名词表——effect / exposure / impact 启发式

无来源的列一律取列默认值，不编造语义。cfg_config 不在范围内，不生成任何语句。
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

import psycopg2
import yaml

REPO = Path(__file__).resolve().parents[1]
CATALOG_YAML = REPO / "docs" / "scene" / "parameter-catalog.yaml"
PROD_YAML = REPO / "config" / "local" / "prod.yaml"
OUT_SQL = REPO / "state" / "rebuild_parameter_catalog_20261222.sql"

DSN = "postgresql://ai-user:admin123@localhost:5432/s2s_db"

CATALOG_VERSION = "s2s-parameter-catalog-v2"
GENERATED_FROM = "src/speech_to_speech code scan only"

# 复用 sync_parameter_catalog.py 的词表，保证与既有目录同口径。
SECRET_HINTS = ("api_key", "apikey", "secret", "password")
CONNECTION_HINTS = ("model_name", "base_url", "baseurl", "api_base", "endpoint", "backend", "model")
COMMON_HINTS = (
    "device", "dtype", "language", "voice", "speed", "sample_rate", "timeout",
    "blocksize", "prompt", "instruct", "temperature", "max_new_tokens", "top_p",
)
RESTART_HINTS = ("enable", "force", "require", "must_")

_MISSING = object()


def resolve(node: Any, dotted: str) -> Any:
    cur = node
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return _MISSING
        cur = cur[part]
    return cur


def infer_type(value: Any) -> str:
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "float"
    if isinstance(value, list):
        return "array"
    return "string"


def default_text(value: Any) -> str | None:
    """default_value 是 Text 列；bool 落 'true'/'false'，与既有目录写法一致。"""
    if value is _MISSING or value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def effect_of(name: str) -> str:
    low = name.lower()
    return "restart" if any(h in low for h in RESTART_HINTS) else "startup"


def exposure_of(name: str) -> str:
    low = name.lower()
    if any(h in low for h in SECRET_HINTS) or low.endswith("_token"):
        return "ops"
    if any(h in low for h in CONNECTION_HINTS):
        return "advanced"
    if any(h in low for h in COMMON_HINTS):
        return "advanced"
    return "expert"


def impact_of(stage: str, name: str) -> str:
    low = name.lower()
    if stage in {"runtime", "server"}:
        return "process"
    if any(h in low for h in ("language", "voice", "prompt", "instruct", "persona")):
        return "session"
    return "pipeline"


def sql_str(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def sql_json(value: Any) -> str:
    return "'" + json.dumps(value, ensure_ascii=False).replace("'", "''") + "'::json"


# ---------------------------------------------------------------- catalog rows

INSERT_COLUMNS = [
    "catalog_version", "stage", "backend", "name", "param_type", "default_value",
    "choices_json", "is_required", "source_priority", "effect", "exposure", "impact",
    "change_cost", "risk", "source_ref", "what", "scope", "product_baseline", "anchor",
    "backend_key", "capability_key", "value_source", "depends_on", "mutex_group",
    "default_policy", "unit", "step", "ui_group", "capability_order",
    "generated_from", "generated_at", "is_deleted",
]


def build_row(e: dict[str, Any], prod: Any) -> dict[str, Any]:
    stage = e["stage"]
    backend = e.get("backend")
    name = e["name"]
    yaml_path = e["yaml_path"]
    value = resolve(prod, yaml_path)
    return {
        "stage": stage,
        "backend": backend,
        "name": name,
        "param_type": infer_type(value),
        "default_value": default_text(value),
        "effect": effect_of(name),
        "exposure": exposure_of(name),
        "impact": impact_of(stage, name),
        "source_ref": yaml_path,
        "scope": e["scope"],
        "backend_key": f"{backend}.{name}" if backend else name,
        "yaml_path": yaml_path,
    }


def insert_sql(r: dict[str, Any], today: str) -> str:
    vals: dict[str, Any] = {
        "catalog_version": CATALOG_VERSION,
        "stage": r["stage"],
        "backend": r["backend"],
        "name": r["name"],
        "param_type": r["param_type"],
        "default_value": r["default_value"],
        "choices_json": sql_json([]),
        "is_required": False,
        "source_priority": sql_json([]),
        "effect": r["effect"],
        "exposure": r["exposure"],
        "impact": r["impact"],
        "change_cost": "",
        "risk": None,
        "source_ref": r["source_ref"],
        "what": "",
        "scope": r["scope"],
        "product_baseline": None,
        "anchor": "",
        "backend_key": r["backend_key"],
        "capability_key": None,
        "value_source": "static",
        "depends_on": sql_json([]),
        "mutex_group": None,
        "default_policy": "model_then_catalog",
        "unit": None,
        "step": None,
        "ui_group": None,
        "capability_order": 0,
        "generated_from": GENERATED_FROM,
        "generated_at": today,
        "is_deleted": False,
    }
    rendered = []
    for col in INSERT_COLUMNS:
        v = vals[col]
        rendered.append(v if isinstance(v, str) and (v.startswith("'") or v == "NULL") else sql_str(v))
    cols = ", ".join(INSERT_COLUMNS)
    return f"INSERT INTO mdl_parameter_catalog ({cols}) VALUES ({', '.join(rendered)});"


# ------------------------------------------------------- machine config mapping

BLOCK_STAGES = {"blocks", "pipelines", "runtime", "integrations", "deployment", "evals"}


def new_key_candidates(old_key: str) -> list[str]:
    """旧 param_key（stage.field 形式）-> 新目录 yaml_path 的候选，按优先级。"""
    parts = old_key.split(".")
    if len(parts) < 2:
        return []
    stage, field = parts[0], ".".join(parts[1:])
    if stage in BLOCK_STAGES:
        return [old_key]
    return [f"blocks.{stage}.{field}", f"blocks.{stage}.settings.{field}"]


def fetch_machine_keys(cur, table: str) -> list[str]:
    cur.execute(f"SELECT DISTINCT param_key FROM {table} ORDER BY param_key")
    return [r[0] for r in cur.fetchall()]


def machine_section(cur, table: str, new_keys: set[str]) -> tuple[list[str], dict[str, int]]:
    old_keys = fetch_machine_keys(cur, table)
    lines = [f"-- {table}：映射到新键的 UPDATE，映射不上的 DELETE"]
    stats = {"update": 0, "delete": 0, "conflict": 0}

    for old in old_keys:
        target = next((c for c in new_key_candidates(old) if c in new_keys), None)
        if target is None:
            lines.append(f"DELETE FROM {table} WHERE param_key = {sql_str(old)};")
            stats["delete"] += 1
            continue
        # 目标键已存在则删除旧行，避免唯一约束冲突（若有）。
        cur.execute(f"SELECT COUNT(*) FROM {table} WHERE param_key = %s", (target,))
        exists = cur.fetchone()[0] > 0
        if exists:
            lines.append(f"DELETE FROM {table} WHERE param_key = {sql_str(old)};  -- 目标键 {target} 已存在")
            stats["conflict"] += 1
        else:
            lines.append(f"UPDATE {table} SET param_key = {sql_str(target)} WHERE param_key = {sql_str(old)};")
            stats["update"] += 1
    return lines, stats


def main() -> int:
    catalog = yaml.safe_load(CATALOG_YAML.read_text(encoding="utf-8"))
    prod = yaml.safe_load(PROD_YAML.read_text(encoding="utf-8"))
    entries = catalog["parameters"]
    new_keys = {e["yaml_path"] for e in entries}

    rows = [build_row(e, prod) for e in entries]
    unresolved = [r["yaml_path"] for r in rows if r["default_value"] is None]

    today = date.today().isoformat()
    body: list[str] = []
    body.append(f"-- 参数数据清理重建  生成于 {today}")
    body.append(f"-- 标准: {CATALOG_YAML.relative_to(REPO).as_posix()} ({CATALOG_VERSION}, {len(entries)} 条)")
    body.append("-- 值来源: config/local/prod.yaml 实际值；无来源列取列默认值")
    body.append("-- cfg_config 不在范围内，本脚本不包含其任何语句")
    body.append("BEGIN;")
    body.append("")
    body.append("-- ========== 阶段一：清理 mdl_parameter_catalog（全量物理删除后重建） ==========")
    body.append("DELETE FROM mdl_parameter_catalog;")
    body.append("")
    body.append(f"-- ========== 阶段二：按新标准重建（{len(entries)} 行） ==========")
    for r in rows:
        body.append(insert_sql(r, today))
    body.append("")
    body.append("-- ========== 阶段三：机器配置表键迁移 ==========")

    stats_all: dict[str, dict[str, int]] = {}
    with psycopg2.connect(DSN) as conn:
        with conn.cursor() as cur:
            for table in ("cfg_machine_value", "cfg_machine_draft"):
                lines, stats = machine_section(cur, table, new_keys)
                stats_all[table] = stats
                body.extend(lines)
                body.append("")

    body.append("COMMIT;")
    OUT_SQL.write_text("\n".join(body) + "\n", encoding="utf-8")

    print(f"catalog rows: {len(rows)}")
    print(f"unresolved default_value (no value in prod.yaml): {len(unresolved)}")
    for p in unresolved:
        print(f"  - {p}")
    for t, s in stats_all.items():
        print(f"{t}: update={s['update']} delete={s['delete']} conflict={s['conflict']}")
    print(f"wrote {OUT_SQL.relative_to(REPO).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())