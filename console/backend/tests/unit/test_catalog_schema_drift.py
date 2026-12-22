"""元数据表 ↔ 配置项登记表的一致性守卫（spec 2026-11-17 §4.1）。

登记表（`app/config/_schema.py`）从 `meta_catalog_console_entry` **派生**，所以
仓库里不该存在第二份键清单。真出现漂移，要么是派生逻辑坏了，要么是有人手改了
登记表——两种都要在这里钉住：

- 表里有而登记表没有（= 派生漏了）；
- 类型、取值域、env 名与 settings 字段对不上；
- 控制台自己的条目漏进了 pipeline 参数树（部署页会被污染）。
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

from app.config import _schema
from app.services import catalog_service

BACKEND = Path(__file__).resolve().parents[2]
REPO = BACKEND.parent.parent

# 校验脚本住在 scripts/ 下，不是一个包；按路径导入它，好让测试与 CI 用同一套判定。
sys.path.insert(0, str(BACKEND / "scripts"))

import validate_catalog_schema as validator  # noqa: E402

CONSOLE_STAGES = {"app", "console", "allocator", "demo", "bootstrap"}


@pytest.fixture
def entries() -> list[dict]:
    _schema.invalidate()
    return validator.load_db_entries()


def _find(entries: list[dict], stage: str, name: str) -> dict:
    for entry in entries:
        if entry.get("stage") == stage and entry.get("name") == name:
            return entry
    raise AssertionError(f"元数据表里没有 {stage}.{name}")


def test_the_registry_is_derived_from_the_database(entries):
    assert _schema.catalog_ok() is True
    assert _schema.catalog_source() == "db"
    assert {item.key for item in _schema.items()} == {
        f"{entry['stage']}.{entry['name']}" for entry in entries
    }


def test_the_table_and_the_registry_agree(entries):
    assert validator.check_consistency(entries, _schema.items()) == []


def test_the_gate_passes_on_the_seeded_database():
    # main() 直接 parse_args()：pytest 的 -q 会被误当脚本参数，显式传空 argv。
    assert validator.main([]) == 0


def test_an_entry_without_a_registry_item_fails(entries):
    broken = copy.deepcopy(entries)
    broken.append(
        {
            "stage": "console",
            "name": "ghost",
            "type": "string",
            "env": "CONSOLE_GHOST",
            "choices": [],
            "effect": "hot",
            "what": "只存在于表里的幽灵项",
            "source_ref": "console/backend/app/config/_console.py:ConsoleSettings.ghost",
        }
    )
    errors = validator.check_consistency(broken, _schema.items())
    assert any("console.ghost" in error and "登记表没有" in error for error in errors)


def test_a_type_that_contradicts_the_settings_fails(entries):
    broken = copy.deepcopy(entries)
    _find(broken, "console", "lb_mode")["type"] = "integer"
    errors = validator.check_consistency(broken, _schema.items())
    assert any("console.lb_mode" in error for error in errors)


def test_choices_that_cannot_be_parsed_as_the_type_fail(entries):
    broken = copy.deepcopy(entries)
    _find(broken, "allocator", "probe_interval_s")["choices"] = ["often"]
    errors = validator.check_consistency(broken, _schema.items())
    assert any("allocator.probe_interval_s" in error for error in errors)


def test_an_env_name_the_settings_do_not_read_fails(entries):
    broken = copy.deepcopy(entries)
    _find(broken, "allocator", "probe_interval_s")["env"] = "PROBE_INTERVAL"
    errors = validator.check_consistency(broken, _schema.items())
    assert any("INSTANCE_PROBE_INTERVAL_S" in error for error in errors)


def test_console_entries_do_not_leak_into_the_pipeline_catalog():
    catalog_service.invalidate()
    loaded = catalog_service.load()
    assert loaded.available is True
    assert not any(entry.stage in CONSOLE_STAGES for entry in loaded.entries)
    # 平台种子的权威宿主在 console/backend/app/seed_data（docs/scene 下的同名文件
    # 自 2026-12-22 起仅为参数文档，不允许被程序/测试引用）。
    assert BACKEND.joinpath("app", "seed_data", "parameter-catalog.yaml").is_file()
