"""从 parameter-catalog.yaml 生成 PostgreSQL 播种 SQL。

**定位（2026-12-17）**：参数目录 YAML 已不再是运行时依赖——console 只认数据库里的
`meta_catalog_entry` / `meta_catalog_console_entry`。本脚本把 YAML 当作**播种材料**
生成 SQL，供首次部署/重置时灌库（运行时零引用）。

输出三个部分：
  1. meta_catalog_entry (parameters 段, 228 行)
  2. meta_catalog_console_entry (console_parameters 段, 58 行)
  3. cfg_config (console_parameters 段默认值 ON CONFLICT upsert)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml


# __file__ = .../speech-to-speech-src/console/backend/scripts/xxx.py
# 种子 YAML 的权威宿主在 console/backend/app/seed_data（2026-12-22 迁移）；
# 生成的播种 SQL 仍输出到 docs/scene 供首次部署/initdb 使用。
CATALOG_PATH = Path(__file__).resolve().parents[1] / "app" / "seed_data" / "parameter-catalog.yaml"
OUT_DIR = Path(__file__).resolve().parents[3] / "docs" / "scene"


def sql_esc(value):
    """把 Python 值转成 PostgreSQL 字面量字符串。"""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, (list, dict)):
        return "'" + json.dumps(value, ensure_ascii=False).replace("'", "''") + "'::jsonb"
    s = str(value)
    return "'" + s.replace("'", "''") + "'"


def text_esc(value):
    """字符串转 TEXT 列字面量（不带 jsonb 标签）。"""
    if value is None:
        return "NULL"
    return "'" + str(value).replace("'", "''") + "'"


def default_to_text(value):
    """catalog 的 default 列 → cfg_config.value（字符串形态）。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def cfg_value_type(catalog_type: str) -> str:
    """catalog 的 type → cfg_config 里用的 value_type。"""
    mapping = {
        "string": "str",
        "integer": "int",
        "float": "float",
        "boolean": "bool",
    }
    return mapping.get(catalog_type, "str")


def emit_meta_entries(params, schema, gen_from, gen_at, out):
    out.write(f"-- ==================================================================\n")
    out.write(f"-- meta_catalog_entry  (parameters 段, {len(params)} 行)\n")
    out.write(f"-- DB 是元数据真源，前端可 CRUD，这里用 ON CONFLICT DO NOTHING 幂等播种\n")
    out.write(f"-- 需要整体重置时：TRUNCATE meta_catalog_entry RESTART IDENTITY;\n")
    out.write(f"-- ==================================================================\n")
    out.write("INSERT INTO meta_catalog_entry\n")
    out.write("    (catalog_version, stage, backend, name, param_type, default_value,\n")
    out.write("     choices_json, is_required, source_priority, effect, exposure, impact,\n")
    out.write("     change_cost, risk, source_ref, what, scope, product_baseline, anchor,\n")
    out.write("     generated_from, generated_at)\n")
    out.write("VALUES\n")
    rows = []
    for e in params:
        backend = e.get("backend")
        dv = e.get("default")
        # default_value 用 TEXT 存；标量直接字符串化，复杂值 JSON 序列化
        if dv is None:
            dv_col = "NULL"
        elif isinstance(dv, (list, dict)):
            dv_col = text_esc(json.dumps(dv, ensure_ascii=False))
        else:
            dv_col = text_esc(dv)
        pb = e.get("product_baseline")
        # product_baseline 是 JSON 列：标量也必须 JSON 序列化
        if pb is None:
            pb_col = "NULL"
        else:
            pb_col = "'" + json.dumps(pb, ensure_ascii=False).replace("'", "''") + "'::jsonb"
        row = ", ".join([
            text_esc(schema),                                     # catalog_version
            text_esc(e["stage"]),                                 # stage
            text_esc(backend) if backend is not None else "NULL", # backend
            text_esc(e["name"]),                                  # name
            text_esc(e["type"]),                                  # param_type
            dv_col,                                               # default_value
            sql_esc(e.get("choices", [])),                        # choices_json
            sql_esc(bool(e.get("required", False))),              # is_required
            sql_esc(e.get("source_priority", [])),                # source_priority
            text_esc(e.get("effect", "")),                        # effect
            text_esc(e.get("exposure", "")),                      # exposure
            text_esc(e.get("impact", "")),                        # impact
            text_esc(e.get("change_cost", "")),                   # change_cost
            text_esc(e.get("risk") or ""),                        # risk
            text_esc(e.get("source_ref", "")),                    # source_ref
            text_esc(e.get("what", "")),                          # what
            text_esc(e.get("scope", "")),                         # scope
            pb_col,                                                  # product_baseline
            text_esc(e.get("anchor", "")),                        # anchor
            text_esc(gen_from),                                   # generated_from
            text_esc(gen_at),                                     # generated_at
        ])
        rows.append("    (" + row + ")")
    out.write(",\n".join(rows) + "\n")
    out.write("ON CONFLICT (stage, backend, name) WHERE is_deleted = FALSE DO NOTHING;\n\n")


def emit_meta_console(console, schema, out):
    out.write(f"-- ==================================================================\n")
    out.write(f"-- meta_catalog_console_entry  (console_parameters 段, {len(console)} 行)\n")
    out.write(f"-- DB 是元数据真源，前端可 CRUD，这里用 ON CONFLICT DO NOTHING 幂等播种\n")
    out.write(f"-- 需要整体重置时：TRUNCATE meta_catalog_console_entry RESTART IDENTITY;\n")
    out.write(f"-- ==================================================================\n")
    out.write("INSERT INTO meta_catalog_console_entry\n")
    out.write("    (catalog_version, stage, name, env_name, param_type, choices_json,\n")
    out.write("     minimum, maximum, is_required, source_priority, effect, exposure,\n")
    out.write("     impact, change_cost, risk, source_ref, what)\n")
    out.write("VALUES\n")
    rows = []
    for e in console:
        # minimum / maximum：catalog 里是数字（int/float）或 null
        mn = e.get("minimum")
        mx = e.get("maximum")
        row = ", ".join([
            text_esc(schema),                           # catalog_version
            text_esc(e["stage"]),                       # stage
            text_esc(e["name"]),                        # name
            text_esc(e.get("env", "")),                 # env_name
            text_esc(e["type"]),                        # param_type
            sql_esc(e.get("choices", [])),              # choices_json
            sql_esc(float(mn)) if mn is not None else "NULL",  # minimum
            sql_esc(float(mx)) if mx is not None else "NULL",  # maximum
            sql_esc(bool(e.get("required", False))),    # is_required
            sql_esc(e.get("source_priority", [])),      # source_priority
            text_esc(e.get("effect", "")),              # effect
            text_esc(e.get("exposure", "")),            # exposure
            text_esc(e.get("impact", "")),              # impact
            text_esc(e.get("change_cost", "")),         # change_cost
            text_esc(e.get("risk") or ""),              # risk
            text_esc(e.get("source_ref", "")),          # source_ref
            text_esc(e.get("what", "")),                # what
        ])
        rows.append("    (" + row + ")")
    out.write(",\n".join(rows) + "\n")
    out.write("ON CONFLICT (stage, name) WHERE is_deleted = FALSE DO NOTHING;\n\n")


def emit_cfg_config_seed(console, out):
    """console_parameters 段 → cfg_config 表默认值播种。

    cfg_config 表结构（当前实际形态，见 alembic 0041_drop_unused_config_columns
    后的样子）：
        id / config_key UNIQUE / value / description / restart_required
        / updated_by / created_at NOT NULL (无 server_default!)
        / updated_at NOT NULL (无 server_default!)

    created_at / updated_at 由 ORM 层维护、DDL 没给 server_default，
    所以 INSERT 必须显式给 NOW()。
    """
    out.write(f"-- ==================================================================\n")
    out.write(f"-- cfg_config  (console_parameters 段默认值播种, {len(console)} 行)\n")
    out.write(f"-- 只插不存在的行：ON CONFLICT 只更新元数据列，保留用户已改的值\n")
    out.write(f"-- ==================================================================\n\n")
    out.write("INSERT INTO cfg_config\n")
    out.write("    (config_key, value, description, restart_required, updated_by,\n")
    out.write("     created_at, updated_at)\n")
    out.write("VALUES\n")
    rows = []
    for e in console:
        key = f"{e['stage']}.{e['name']}"
        val = default_to_text(e.get("default"))
        desc = e.get("what", "") or ""
        restart = e.get("effect", "hot") == "startup"
        row = ", ".join([
            text_esc(key),                           # config_key
            text_esc(val),                           # value (默认值)
            text_esc(desc),                          # description
            sql_esc(restart),                        # restart_required
            text_esc("catalog-seed"),                # updated_by
            "NOW()",                                 # created_at
            "NOW()",                                 # updated_at
        ])
        rows.append("    (" + row + ")")
    out.write(",\n".join(rows))
    out.write("""
ON CONFLICT (config_key) DO UPDATE SET
    description       = EXCLUDED.description,
    restart_required  = EXCLUDED.restart_required,
    updated_by        = EXCLUDED.updated_by,
    updated_at        = NOW()
WHERE cfg_config.description IS DISTINCT FROM EXCLUDED.description
   OR cfg_config.restart_required IS DISTINCT FROM EXCLUDED.restart_required;

""")


def main() -> int:
    with open(CATALOG_PATH, encoding="utf-8") as f:
        doc = yaml.safe_load(f)

    schema = doc["schema"]
    gen_from = doc.get("generated_from", "")
    gen_at = doc.get("generated_at", "")
    params = doc.get("parameters", [])
    console = doc.get("console_parameters", [])

    if not isinstance(doc, dict) or not schema.startswith("s2s-parameter-catalog"):
        print(f"[ERROR] {CATALOG_PATH} 不是有效的 parameter-catalog", file=sys.stderr)
        return 1

    out_path = OUT_DIR / "parameter-catalog-seed.sql"
    with open(out_path, "w", encoding="utf-8") as out:
        out.write(f"-- ==================================================================\n")
        out.write(f"-- parameter-catalog.yaml → PostgreSQL 播种 SQL\n")
        out.write(f"-- DB 是元数据真源，前端可 CRUD，这里用 ON CONFLICT DO NOTHING 幂等播种\n")
        out.write(f"-- 生成源: {CATALOG_PATH}\n")
        out.write(f"-- catalog schema  : {schema}\n")
        out.write(f"-- generated_from  : {gen_from}\n")
        out.write(f"-- generated_at    : {gen_at}\n")
        out.write(f"-- parameters 段   : {len(params)} 行 → meta_catalog_entry\n")
        out.write(f"-- console_parameters 段: {len(console)} 行 → meta_catalog_console_entry + cfg_config\n")
        out.write(f"-- 目标方言: PostgreSQL 14+\n")
        out.write(f"-- 执行顺序: 先跑 Alembic 0044_meta_catalog 建表, 再执行本文件\n")
        out.write(f"-- 幂等策略: meta_catalog 两张表 ON CONFLICT DO NOTHING;\n")
        out.write(f"--           cfg_config ON CONFLICT DO UPDATE (保留用户值)\n")
        out.write(f"-- 整体重置: TRUNCATE meta_catalog_entry, meta_catalog_console_entry RESTART IDENTITY;\n")
        out.write(f"--           cfg_config 手动删除后重新播种\n")
        out.write(f"-- ==================================================================\n\n")

        emit_meta_entries(params, schema, gen_from, gen_at, out)
        emit_meta_console(console, schema, out)
        emit_cfg_config_seed(console, out)

    print(f"[OK] 已生成 {out_path}")
    print(f"     meta_catalog_entry           : {len(params)} 行")
    print(f"     meta_catalog_console_entry   : {len(console)} 行")
    print(f"     cfg_config (upsert 默认值)   : {len(console)} 行")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
