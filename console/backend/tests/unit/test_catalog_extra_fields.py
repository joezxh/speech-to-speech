"""Task 19：参数目录四字段（what/scope/product_baseline/anchor）+ scenarios.yaml
+ 两道 CI 校验闸（表 ↔ 登记表一致、场景键与建议值合法）。

目录与登记表都只认数据库（2026-12-17）；仓库里的 YAML 只是播种材料。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import yaml

from app.services import catalog_service

REPO = Path(__file__).resolve().parents[4]
# 平台 schema 种子的权威宿主在 console 自有目录；docs/scene 下的同名 parameter-catalog
# YAML 仅为人工/Agent 可读的参数文档，测试不得引用。
CATALOG = Path(__file__).resolve().parents[2] / "app" / "seed_data" / "parameter-catalog.yaml"
SCENARIOS = REPO / "docs" / "scenarios.yaml"
SCRIPTS = REPO / "console" / "backend" / "scripts"


def _db_catalog():
    catalog_service.invalidate()
    return catalog_service.load()


def test_real_catalog_exposes_four_new_fields():
    catalog = _db_catalog()
    assert catalog.available
    extras = [entry for entry in catalog.entries if entry.what and entry.scope and entry.anchor]
    assert len(extras) > 0, "至少有条目带 what/scope/anchor 草稿字段"
    assert any(entry.product_baseline is not None for entry in catalog.entries), "存在产品基线值"

    entry = next(item for item in catalog.entries if item.what)
    payload = entry.as_json()
    for key in ("what", "scope", "product_baseline", "anchor"):
        assert key in payload


def test_exposure_ops_count_matches_the_seeded_catalog():
    catalog = _db_catalog()
    # 2026-12-17：目录全量同步到最新代码后，ops 条目为 82 条；这条断言是漂移闸，
    # 目录新增/改级时要显式更新这里，避免展示层悄悄漏掉新开关。
    assert len([e for e in catalog.entries if e.exposure == "ops"]) == 82


def test_scenarios_reference_existing_keys_and_valid_choices():
    scenarios = yaml.safe_load(SCENARIOS.read_text(encoding="utf-8"))
    catalog = _db_catalog()
    index = catalog.by_key()
    assert set(scenarios["scenarios"]) == {"latency", "slow", "edge", "mix"}
    for name, scenario in scenarios["scenarios"].items():
        for patch in scenario["patches"]:
            key = patch["key"]
            assert key in index, f"{name}: {key} 不在目录"
            entry = index[key]
            if entry.choices:
                assert str(patch["value"]) in entry.choices, f"{name}: {key}={patch['value']} 不在 choices"
            for field in ("note", "why", "gain", "cost", "risk"):
                assert set(scenario[field]) == {"en", "zh"}, f"{name}.{field} 缺双语"
            assert index[key].product_baseline is not None, f"{name}: {key} 缺 product_baseline (N4)"


def test_validate_scripts_pass_on_the_seeded_database():
    for name in ("validate_catalog_schema.py", "validate_scenarios.py"):
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / name)],
            capture_output=True, text=True, cwd=str(REPO), check=False,
        )
        assert result.returncode == 0, f"{name}: {result.stderr[-500:]}{result.stdout[-500:]}"


def test_catalog_covers_every_registered_backend_param():
    """代码导出的后端 schema 字段必须在参数目录中逐项存在，且无旧后端名残留。"""
    import json

    document = yaml.safe_load(CATALOG.read_text(encoding="utf-8"))
    schemas = json.loads(
        (REPO / "console" / "backend" / "app" / "seed_data" / "param_schemas.json").read_text(
            encoding="utf-8"
        )
    )
    aliases = {"openai_compatible": "openai", "voxcpm2": "voxcpm"}
    have = {
        (item["stage"], aliases.get(item.get("backend"), item.get("backend")), item["name"])
        for item in document["parameters"]
    }
    missing = []
    for backend_key, schema in schemas.items():
        stage, backend = backend_key.split(".", 1)
        backend = aliases.get(backend, backend)
        for full_key in schema:
            leaf = full_key.split(".", 1)[1] if "." in full_key else full_key
            if (stage, backend, leaf) not in have:
                missing.append(f"{stage}.{backend}.{leaf}")
    assert missing == []


def test_catalog_has_no_legacy_backend_names():
    document = yaml.safe_load(CATALOG.read_text(encoding="utf-8"))
    backends = {item.get("backend") for item in document["parameters"] if item.get("backend")}
    assert "openai_compatible" not in backends
    assert "voxcpm2" not in backends
    scopes = {item.get("scope") for item in document["parameters"]}
    assert scopes <= {"global", "pipeline", "model", "service"}


def test_validate_catalog_schema_fails_on_injected_inconsistency(tmp_path):
    document = yaml.safe_load(CATALOG.read_text(encoding="utf-8"))
    # 人为删掉一个参数的字段 → 灌进临时库后与 settings 字段对不上，必须非零退出。
    document["console_parameters"][0].pop("type", None)
    fake = tmp_path / "bad-catalog.yaml"
    fake.write_text(yaml.safe_dump(document, allow_unicode=True), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "validate_catalog_schema.py"), "--catalog", str(fake)],
        capture_output=True, text=True, cwd=str(REPO), check=False,
    )
    assert result.returncode != 0
