"""执行后验证：目录 149 行与 docs YAML 完全一致；机器配置键全部落在新键空间；cfg_config 未受影响。"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import psycopg2
import yaml

REPO = Path(__file__).resolve().parents[1]
DSN = "postgresql://ai-user:admin123@localhost:5432/s2s_db"

catalog = yaml.safe_load((REPO / "docs/scene/parameter-catalog.yaml").read_text(encoding="utf-8"))
entries = catalog["parameters"]
yaml_triples = {(e["stage"], e["backend"], e["name"]) for e in entries}
yaml_paths = {e["yaml_path"] for e in entries}
yaml_scope = {e["yaml_path"]: e["scope"] for e in entries}

failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))
    if not ok:
        failures.append(name)


with psycopg2.connect(DSN) as conn:
    cur = conn.cursor()

    # 1. 行数与版本
    cur.execute("SELECT COUNT(*), COUNT(*) FILTER (WHERE catalog_version='s2s-parameter-catalog-v2'), COUNT(*) FILTER (WHERE is_deleted) FROM mdl_parameter_catalog")
    total, v2, deleted = cur.fetchone()
    check("catalog 总行数=149", total == 149, f"total={total}")
    check("catalog_version 全部为 v2", v2 == 149, f"v2={v2}")
    check("无软删除残留", deleted == 0, f"deleted={deleted}")

    # 2. (stage, backend, name) 三元组与 YAML 完全一致
    cur.execute("SELECT stage, backend, name FROM mdl_parameter_catalog")
    db_triples = {(s, b, n) for s, b, n in cur.fetchall()}
    check("(stage,backend,name) 与 YAML 集合一致", db_triples == yaml_triples,
          f"missing={len(yaml_triples - db_triples)} extra={len(db_triples - yaml_triples)}")

    # 3. stage 分布
    cur.execute("SELECT stage, COUNT(*) FROM mdl_parameter_catalog GROUP BY 1 ORDER BY 1")
    dist = dict(cur.fetchall())
    want = Counter(e["stage"] for e in entries)
    check("stage 分布与 YAML 一致", dist == dict(want), f"db={dist} yaml={dict(want)}")
    old_stages = {"client", "deploy", "env", "llm", "server", "stt", "tts", "vad"}
    check("旧 stage 无残留", not (set(dist) & old_stages), f"found={set(dist) & old_stages}")

    # 4. source_ref 与 yaml_path 一一对应；scope 正确
    cur.execute("SELECT source_ref, scope FROM mdl_parameter_catalog")
    pairs = cur.fetchall()
    mismatch = [(p, s) for p, s in pairs if yaml_scope.get(p) != s]
    check("source_ref 全部对应 YAML yaml_path 且 scope 一致", not mismatch, f"mismatch={len(mismatch)}")
    cur.execute("SELECT DISTINCT source_ref FROM mdl_parameter_catalog")
    db_paths = {r[0] for r in cur.fetchall()}
    check("source_ref 集合 == YAML yaml_path 集合", db_paths == yaml_paths,
          f"missing={len(yaml_paths - db_paths)} extra={len(db_paths - yaml_paths)}")

    # 5. NOT NULL 关键列非空、取值合法
    cur.execute("""SELECT COUNT(*) FROM mdl_parameter_catalog
                   WHERE param_type NOT IN ('string','integer','float','boolean','array')
                      OR effect NOT IN ('startup','restart')
                      OR exposure NOT IN ('ops','advanced','expert')
                      OR impact NOT IN ('session','pipeline','platform','container','process')""")
    check("param_type/effect/exposure/impact 取值域合法", cur.fetchone()[0] == 0)
    cur.execute("SELECT COUNT(*) FROM mdl_parameter_catalog WHERE param_type IS NULL OR effect IS NULL OR exposure IS NULL OR source_ref IS NULL OR scope IS NULL OR backend_key IS NULL")
    check("关键列无 NULL", cur.fetchone()[0] == 0)

    # 6. default_value 抽样（来自 prod.yaml 实际值）
    cur.execute("SELECT default_value FROM mdl_parameter_catalog WHERE source_ref='blocks.vad.settings.thresh'")
    check("blocks.vad.settings.thresh 默认值=0.6", cur.fetchone()[0] == "0.6")
    cur.execute("SELECT default_value FROM mdl_parameter_catalog WHERE source_ref='blocks.stt.backend'")
    check("blocks.stt.backend 默认值=sense-voice", cur.fetchone()[0] == "sense-voice")
    cur.execute("SELECT default_value FROM mdl_parameter_catalog WHERE source_ref='blocks.llm.settings.model_name'")
    check("blocks.llm.settings.model_name 默认值来自 prod.yaml", cur.fetchone()[0] == "qwen4-35b-a3b-ud-q8_k_xl")

    # 7. 机器配置表：所有键都在新目录键空间内
    for table, expect in (("cfg_machine_value", 17), ("cfg_machine_draft", 24)):
        cur.execute(f"SELECT COUNT(*) FROM {table}")
        n = cur.fetchone()[0]
        check(f"{table} 行数", n == expect, f"n={n} expect={expect}")
        cur.execute(f"SELECT DISTINCT param_key FROM {table}")
        keys = {r[0] for r in cur.fetchall()}
        orphan = keys - yaml_paths
        check(f"{table} 无孤儿键（全部命中新目录）", not orphan, f"orphan={sorted(orphan)[:5]}")
        cur.execute(f"SELECT DISTINCT machine_id FROM {table}")
        mids = [r[0] for r in cur.fetchall()]
        cur.execute("SELECT COUNT(*) FROM bas_machine WHERE machine_id = ANY(%s)", (mids,))
        check(f"{table} machine_id 外键完整", cur.fetchone()[0] == len(mids), f"machine_ids={mids}")

    # 8. cfg_config 未受影响
    cur.execute("SELECT COUNT(*) FROM cfg_config")
    check("cfg_config 仍为 801 行", cur.fetchone()[0] == 801)

print()
if failures:
    print(f"FAILED: {failures}")
    raise SystemExit(1)
print("ALL CHECKS PASSED")