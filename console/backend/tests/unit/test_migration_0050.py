"""0050 迁移守卫：控制台字段 + 41 个种子后端预置 + 幂等 + downgrade（TDD RED → GREEN）。"""

from __future__ import annotations

import importlib.util
import json
import pathlib

import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from app.config import database

BACKEND_ROOT = pathlib.Path(__file__).resolve().parents[2]
MIGRATION_PATH = BACKEND_ROOT / "alembic/versions/0050_mdl_backend_console_fields.py"
PREV_REVISION = "0049_refresh_comments"
EXPECTED_COLUMNS = {"display_name", "description", "notes", "status", "doc_url"}
# 手工核对：console/backend/app/seed_data/model_cards.json 的 backends 段当前 41 条（含 stt.none / vad.firered）。
EXPECTED_BACKEND_COUNT = 41
EXPECTED_KEYS = {"llm.transformers", "llm.chat-completions", "stt.none", "tts.firered-tts3", "vad.firered"}


def _config() -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    return cfg


def _mod():
    assert MIGRATION_PATH.exists(), f"missing migration: {MIGRATION_PATH.name}"
    spec = importlib.util.spec_from_file_location("m0050", MIGRATION_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _upgrade(monkeypatch, url: str) -> None:
    monkeypatch.setattr(database, "database_url", url)
    command.upgrade(_config(), "head")


def _count(url: str) -> int:
    engine = sa.create_engine(url)
    try:
        with engine.connect() as conn:
            return conn.execute(sa.text("SELECT COUNT(*) FROM mdl_backend")).scalar_one()
    finally:
        engine.dispose()


def test_data_rows_match_seed_json():
    """迁移常量必须与种子文件同键（41 条），否则新库缺后端。"""
    mod = _mod()
    keys = {r["backend_key"] for r in mod._BACKEND_ROWS}
    assert len(mod._BACKEND_ROWS) == EXPECTED_BACKEND_COUNT
    assert EXPECTED_KEYS <= keys


def test_upgrade_adds_columns_and_seeds_backends(tmp_path, monkeypatch):
    """upgrade 后列齐全，41 行以 builtin_seed/implemented 预置且带 param_schema。"""
    url = f"sqlite:///{tmp_path / 'mig.db'}"
    _upgrade(monkeypatch, url)
    engine = sa.create_engine(url)
    try:
        inspector = sa.inspect(engine)
        assert EXPECTED_COLUMNS <= {c["name"] for c in inspector.get_columns("mdl_backend")}
        with engine.connect() as conn:
            rows = conn.execute(
                sa.text("SELECT backend_name, source, status, display_name, param_schema FROM mdl_backend")
            ).all()
        assert len(rows) == EXPECTED_BACKEND_COUNT
        assert EXPECTED_KEYS <= {r[0] for r in rows}
        by_key = {r[0]: r for r in rows}
        row = by_key["llm.transformers"]
        assert row[1] == "builtin_seed"
        assert row[2] == "implemented"
        assert row[3] != ""
        schema = json.loads(row[4]) if isinstance(row[4], str) else row[4]
        assert "llm.llm_device" in schema
    finally:
        engine.dispose()


def test_upgrade_is_idempotent(tmp_path, monkeypatch):
    """downgrade 保留行、再 upgrade 不重复插入（重复迁移不能造出 82 行）。"""
    url = f"sqlite:///{tmp_path / 'idem.db'}"
    _upgrade(monkeypatch, url)
    assert _count(url) == EXPECTED_BACKEND_COUNT
    monkeypatch.setattr(database, "database_url", url)
    command.downgrade(_config(), PREV_REVISION)
    command.upgrade(_config(), "head")
    assert _count(url) == EXPECTED_BACKEND_COUNT


def test_downgrade_drops_console_columns(tmp_path, monkeypatch):
    """downgrade 只删 5 列，不动种子行。"""
    url = f"sqlite:///{tmp_path / 'down.db'}"
    _upgrade(monkeypatch, url)
    monkeypatch.setattr(database, "database_url", url)
    command.downgrade(_config(), PREV_REVISION)
    engine = sa.create_engine(url)
    try:
        columns = {c["name"] for c in sa.inspect(engine).get_columns("mdl_backend")}
        assert EXPECTED_COLUMNS.isdisjoint(columns)
    finally:
        engine.dispose()
    assert _count(url) == EXPECTED_BACKEND_COUNT
