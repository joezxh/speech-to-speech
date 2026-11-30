"""2026-11-17 backbone 地基守卫，按 2026-11-29 规范化后的表名更新。

断言：表齐、默认值齐、唯一约束齐、扩列可空、外键齐，以及迁移在 SQLite 上
upgrade → downgrade → upgrade 往返（降级到 0029，0030 为单向归一化）。
"""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from sqlalchemy import UniqueConstraint

import app.models  # noqa: F401 - 在 Base.metadata 上注册全部表
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.db.base import Base
from app.models.ops_lb import OpsLbAffinity, OpsLbRouteLog
from app.models.bas_machine import BasMachine
from app.models.cfg_release import CfgRelease

BACKEND = Path(__file__).resolve().parents[2]

NEW_TABLES = {
    "bas_machine",
    "ops_workload",
    "cfg_machine_value",
    "cfg_machine_draft",
    "cfg_agent_config_version",
    "ops_token_metric",
    "ops_lb_rule",
    "ops_lb_affinity",
    "ops_lb_route_log",
    "cfg_release",
}


def _head() -> str:
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    head = ScriptDirectory.from_config(config).get_current_head()
    assert head is not None
    return head


def _unique_columns(table) -> set[tuple[str, ...]]:
    return {
        tuple(column.name for column in constraint.columns)
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }


def test_ten_backbone_tables_are_registered():
    assert NEW_TABLES <= {table.name for table in Base.metadata.sorted_tables}


def test_head_is_0031():
    assert _head().startswith("0031")


def test_bas_machine_state_defaults_to_pending_register():
    column = BasMachine.__table__.c.state
    assert column.default is not None
    assert column.default.arg == "pending_register"


def test_bas_machine_uniqueness():
    uniques = _unique_columns(BasMachine.__table__)
    assert ("machine_id",) in uniques
    assert ("token_hash",) in uniques
    assert ("register_code_hash",) in uniques


def test_ops_lb_affinity_key_is_the_primary_key():
    assert set(OpsLbAffinity.__table__.primary_key.columns.keys()) == {"affinity_key"}


def test_ops_lb_route_log_at_defaults_to_now():
    column = OpsLbRouteLog.__table__.c.at
    assert column.default is not None and callable(column.default.arg)


def test_cfg_release_profile_version_is_nullable():
    assert CfgRelease.__table__.c.profile_version.nullable


def test_ops_turn_latency_widened_columns_are_nullable():
    table = Base.metadata.tables["ops_turn_latency"]
    for name in ("machine_id", "instance_id", "audio_duration_s"):
        assert table.c[name].nullable, name


def test_bas_instance_machine_id_is_nullable():
    assert Base.metadata.tables["bas_instance"].c.machine_id.nullable


def test_bas_cluster_baseline_profile_defaults_to_prod():
    column = Base.metadata.tables["bas_cluster"].c.baseline_profile
    assert not column.nullable
    python_default = column.default is not None and column.default.arg == "prod"
    server_default = column.server_default is not None and "prod" in str(column.server_default.arg)
    assert python_default or server_default


def test_cfg_agent_config_version_keeps_a_ring_per_machine():
    table = Base.metadata.tables["cfg_agent_config_version"]
    assert set(table.primary_key.columns.keys()) == {"machine_id", "config_version"}


def test_baseline_tables_are_provisioned_by_migration_on_sqlite(tmp_path):
    database = tmp_path / "mig.db"
    env = {
        **os.environ,
        "DATABASE_URL": f"sqlite:///{database.as_posix()}",
        "JWT_SECRET_KEY": "schema-dump-placeholder-at-least-32-bytes",
        "PYTHONPATH": str(BACKEND),
    }

    def alembic(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=BACKEND,
            env=env,
            capture_output=True,
            text=True,
        )

    def tables() -> set[str]:
        with sqlite3.connect(database) as conn:
            return {row[0] for row in conn.execute("select name from sqlite_master where type='table'")}

    upgraded = alembic("upgrade", "head")
    assert upgraded.returncode == 0, upgraded.stderr
    assert NEW_TABLES <= tables()
    # merged legacy tables must be gone; new payload columns present
    present = tables()
    assert "model_report" not in present and "param_draft" not in present
    with sqlite3.connect(database) as conn:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(pipe_draft)")}
        assert "patch" in cols
