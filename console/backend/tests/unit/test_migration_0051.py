"""0051 回填守卫：0049 已有的后端行在 0050 只拿到空展示名，0051 必须从种子元数据回填。"""

from __future__ import annotations

import pathlib

import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from app.config import database

BACKEND_ROOT = pathlib.Path(__file__).resolve().parents[2]
PREV_REVISION = "0049_refresh_comments"


def _config() -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    return cfg


def _upgrade(monkeypatch, url: str, revision: str) -> None:
    monkeypatch.setattr(database, "database_url", url)
    command.upgrade(_config(), revision)


def test_backfills_display_name_for_rows_that_existed_before_0050(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'backfill.db'}"
    _upgrade(monkeypatch, url, PREV_REVISION)
    engine = sa.create_engine(url)
    with engine.begin() as conn:
        conn.execute(sa.text(
            "INSERT INTO mdl_backend (backend_name, kind, config_prefix, capabilities, param_schema, source) "
            "VALUES ('llm.transformers', 'llm', 'llm', '{}', '{}', 'builtin_seed')"
        ))
        conn.execute(sa.text(
            "INSERT INTO mdl_backend (backend_name, kind, config_prefix, capabilities, param_schema, source) "
            "VALUES ('tts.breeze-tts-2', 'unknown', '', '{}', '{}', 'orphan_seed')"
        ))
    _upgrade(monkeypatch, url, "head")
    with engine.connect() as conn:
        row = conn.execute(sa.text(
            "SELECT display_name, description, status FROM mdl_backend WHERE backend_name='llm.transformers'"
        )).one()
        orphan = conn.execute(sa.text(
            "SELECT display_name, description, status FROM mdl_backend WHERE backend_name='tts.breeze-tts-2'"
        )).one()
    assert row[0] == "Transformers 本地推理"
    assert row[1] == "HuggingFace Transformers 进程内推理（CUDA / CPU）"
    assert row[2] == "implemented"
    assert orphan[0] == "tts.breeze-tts-2 孤儿占位"
    assert orphan[2] == "planned"
    engine.dispose()
