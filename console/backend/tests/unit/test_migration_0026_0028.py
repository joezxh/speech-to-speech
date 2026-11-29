"""0026/0027 注册快照迁移：up 建表、down 回收（TDD RED → GREEN）。"""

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
    "model_backend",
    "model_card",
    "model_report",
    "service_registry",
    "model_deployment",
    "pipeline_engine_snapshot",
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
        columns = {c["name"] for c in sa.inspect(engine).get_columns("model_card")}
        assert {"managed_status", "managed_notes", "service_tags", "source"} <= columns
    finally:
        engine.dispose()


def test_downgrade_to_0025_drops_registry_tables(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'mig.db'}"
    _upgrade(monkeypatch, url)
    monkeypatch.setattr(database, "database_url", url)
    command.downgrade(_config(), "0025_pipeline_turn_event")

    engine = sa.create_engine(url)
    try:
        tables = set(sa.inspect(engine).get_table_names())
        assert not (NEW_TABLES & tables)
    finally:
        engine.dispose()
