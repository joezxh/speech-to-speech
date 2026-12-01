"""0034 deploy_agent_sync_run 迁移守卫。"""
from __future__ import annotations

import pathlib

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.runtime import migration
from alembic.script import ScriptDirectory

from app.config import database

BACKEND_ROOT = pathlib.Path(__file__).resolve().parents[2]
TABLE = "deploy_agent_sync_run"
EXPECTED_COLUMNS = {
    "id",
    "machine_id",
    "status",
    "actor",
    "summary",
    "associations",
    "missing",
    "degraded",
    "errors",
    "started_at",
    "finished_at",
    "created_at",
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


def test_upgrade_creates_deploy_agent_sync_run(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'mig.db'}"
    _upgrade(monkeypatch, url)

    engine = sa.create_engine(url)
    try:
        insp = sa.inspect(engine)
        assert TABLE in set(insp.get_table_names())
        columns = {c["name"] for c in insp.get_columns(TABLE)}
        assert EXPECTED_COLUMNS <= columns
        indexes = {idx["name"] for idx in insp.get_indexes(TABLE)}
        assert "ix_deploy_agent_sync_run_machine_id" in indexes
    finally:
        engine.dispose()


def test_downgrade_to_0033_drops_deploy_agent_sync_run(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'mig.db'}"
    _upgrade(monkeypatch, url)
    monkeypatch.setattr(database, "database_url", url)
    command.downgrade(_config(), "0033_model_card_kinds")

    engine = sa.create_engine(url)
    try:
        assert TABLE not in set(sa.inspect(engine).get_table_names())
    finally:
        engine.dispose()
