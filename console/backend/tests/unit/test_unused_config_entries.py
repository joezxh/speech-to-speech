"""配置清理回归闸（2026-12-03）。

三类保护：
1. 目录里的每个键在 app/ 下有真实读取者（复用 CI 校验脚本的判定）；
2. 本次删除的列确实不在 ORM 模型上；
3. 死代码函数与无消费者目录键不得回流。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from sqlalchemy import inspect

BACKEND = Path(__file__).resolve().parents[2]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
SCRIPTS = BACKEND / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import validate_catalog_schema as validator  # noqa: E402

from app.config import _schema  # noqa: E402
from app.models.cfg_config import CfgConfig  # noqa: E402
from app.models.cfg_front_setting import CfgFrontSetting  # noqa: E402
from app.models.cfg_machine_config import CfgMachineValue  # noqa: E402
from app.repositories import mdl_registry_repository  # noqa: E402
from app.repositories.cfg_config_repository import CfgConfigRepository  # noqa: E402


def test_every_catalog_key_has_a_real_consumer():
    entries = validator.load_entries(validator.CATALOG)
    assert validator.check_consumers(entries) == []


def test_catalog_kept_only_keys_with_consumers():
    keys = {item.key for item in _schema.items()}
    removed = {
        "app.cors_origins",
        "app.env",
        "console.pipeline_timeout_s",
        "console.session_data_dir",
    }
    assert not (keys & removed)
    # 真实被 bas_voice_service 消费，但此前没有登记，在线改不到。
    assert "console.voice_precompute_enabled" in keys
    # 这两项有真实读取者，按核实结果保留。
    assert "allocator.queue_enabled" in keys
    assert "console.session_record_enabled" in keys


@pytest.mark.parametrize(
    ("model", "deleted"),
    [
        (CfgConfig, {"value_type", "section", "version"}),
        (CfgFrontSetting, {"value_type"}),
        (CfgMachineValue, {"config_version", "reported_by"}),
    ],
)
def test_write_only_columns_are_gone(model, deleted):
    columns = {column.key for column in inspect(model).columns}
    assert not columns & deleted


def test_columns_with_real_readers_are_kept():
    from app.models.mdl_registry import MdlBackend

    columns = {column.key for column in inspect(MdlBackend).columns}
    assert {
        "capabilities",
        "config_prefix",
        "required_extra",
        "synced_at",
        "vram_mb",
    } <= columns
    assert "observed_at" in {column.key for column in inspect(CfgMachineValue).columns}


def test_dead_repository_helpers_do_not_come_back_except_enabled_backend_list():
    # list_backends 已由 /api/v1/backends 正式启用（三标签页改造），不再是死代码。
    assert hasattr(mdl_registry_repository, "list_backends")
    assert not hasattr(CfgConfigRepository, "delete")


def test_removed_columns_are_not_accepted_by_upserts():
    import inspect as py_inspect

    assert {"value_type", "section", "version"}.isdisjoint(
        py_inspect.signature(CfgConfigRepository.upsert).parameters
    )
    assert {"value_type", "section", "version"}.isdisjoint(
        py_inspect.signature(CfgConfigRepository.insert_missing).parameters
    )
    assert "config_version" not in py_inspect.signature(
        __import__(
            "app.repositories.cfg_machine_config_repository", fromlist=["CfgMachineConfigRepository"]
        ).CfgMachineConfigRepository.upsert_report
    ).parameters
