"""0026/0027 注册快照迁移守卫（表名按 0030 规范化后更新）。"""
from __future__ import annotations

import pathlib

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.runtime import migration
from alembic.script import ScriptDirectory

from app.config import database

BACKEND_ROOT = pathlib.Path(__file__).resolve().parents[2]
NEW_TABLES = {
    "mdl_backend",
    "mdl_card",
    "mdl_service",
    "mdl_deployment",
    "pipe_engine_snapshot",
}


def _config() -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    return cfg


def _upgrade(monkeypatch, url: str) -> None:
    monkeypatch.setattr(database, "database_url", url)
    cfg = _config()
    heads = set(ScriptDirectory.from_config(cfg).get_heads())
    engine = sa.create_engine(url)
    try:
        with engine.begin() as connection:
            current = set(migration.MigrationContext.configure(connection).get_current_heads())
        if not current >= heads:
            command.upgrade(cfg, "head")
    finally:
        engine.dispose()


def test_upgrade_0026_0027_creates_registry_tables(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'mig.db'}"
    _upgrade(monkeypatch, url)

    engine = sa.create_engine(url)
    try:
        tables = set(sa.inspect(engine).get_table_names())
        assert NEW_TABLES <= tables
        columns = {c["name"] for c in sa.inspect(engine).get_columns("mdl_card")}
        assert {"managed_status", "managed_notes", "service_tags", "source"} <= columns
        # 合并后的 model_report 摘要落进快照表
        snap_cols = {c["name"] for c in sa.inspect(engine).get_columns("pipe_engine_snapshot")}
        assert {"payload_digest", "state", "reported_at"} <= snap_cols
    finally:
        engine.dispose()


def test_downgrade_to_0029_returns_to_legacy_names(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'mig.db'}"
    _upgrade(monkeypatch, url)
    monkeypatch.setattr(database, "database_url", url)
    command.downgrade(_config(), "0029_widen_workload_model")

    engine = sa.create_engine(url)
    try:
        tables = set(sa.inspect(engine).get_table_names())
        assert not (NEW_TABLES & tables)
        assert {"model_backend", "model_card", "service_registry"} <= tables
    finally:
        engine.dispose()
