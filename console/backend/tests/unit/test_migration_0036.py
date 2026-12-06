"""0036 统一管线表 pipe_pipeline 迁移守卫（设计 2026-12-01 §5.3 / 计划 Task 1）。

覆盖三点：
1. upgrade 到 0037 后 pipe_pipeline 存在且含 is_template/template_id/profile 列，
   cfg_version 存在 source_pipeline_id/source_template_id/spec_hash 三列（0036 当时的形态；
   后续 0039 已将整表删除，故这里钉在历史 revision 上）；
2. 从 pipe_draft 回填：每 profile 一行 → is_template=false、name=profile、
   document/base_version/revision/schema_version 原样搬入、created_by=updated_by、patch 搬入；
3. downgrade 到 0035 后 pipe_pipeline 不存在。
"""

from __future__ import annotations

import pathlib

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.runtime import migration
from alembic.script import ScriptDirectory

from app.config import database

BACKEND_ROOT = pathlib.Path(__file__).resolve().parents[2]
TABLE = "pipe_pipeline"
EXPECTED_COLUMNS = {
    "id",
    "name",
    "description",
    "is_template",
    "template_id",
    "profile",
    "schema_version",
    "base_version",
    "revision",
    "document",
    "patch",
    "created_by",
    # 0037_pipe_pipeline_updated_by 补列（复审 P2：防回归）。
    "updated_by",
    "created_at",
    "updated_at",
}
CFG_VERSION_NEW_COLUMNS = {"source_pipeline_id", "source_template_id", "spec_hash"}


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


def _seed_pipe_draft_at_0035(url: str) -> None:
    """停在 0035（0036 之前）插入两条 pipe_draft 行，作为回填源。"""
    monkeypatch_url = database.database_url
    try:
        database.database_url = url
        command.upgrade(_config(), "0035_drop_cfg_release")
    finally:
        database.database_url = monkeypatch_url
    engine = sa.create_engine(url)
    try:
        with engine.begin() as connection:
            for profile, doc, base_version, revision in (
                ("prod", {"schemaVersion": 2, "blocks": {"vad": {}}}, 3, 7),
                ("canary", {"schemaVersion": 2, "blocks": {}}, 5, 2),
            ):
                connection.execute(
                    sa.text(
                        "INSERT INTO pipe_draft (profile, base_version, revision, schema_version,"
                        " document, patch, updated_by, updated_at)"
                        " VALUES (:profile, :bv, :rev, 2, :doc, :patch, 'ops.zhang', CURRENT_TIMESTAMP)"
                    ),
                    {
                        "profile": profile,
                        "bv": base_version,
                        "rev": revision,
                        "doc": str(doc).replace("'", '"'),
                        "patch": "{}",
                    },
                )
    finally:
        engine.dispose()


def test_upgrade_creates_pipe_pipeline_and_cfg_version_columns(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'mig.db'}"
    _seed_pipe_draft_at_0035(url)
    monkeypatch.setattr(database, "database_url", url)
    command.upgrade(_config(), "0037_pipe_pipeline_updated_by")

    engine = sa.create_engine(url)
    try:
        insp = sa.inspect(engine)
        assert TABLE in set(insp.get_table_names())
        columns = {c["name"] for c in insp.get_columns(TABLE)}
        assert EXPECTED_COLUMNS <= columns

        cfg_columns = {c["name"] for c in insp.get_columns("cfg_version")}
        assert CFG_VERSION_NEW_COLUMNS <= cfg_columns

        # 回填断言：is_template=false、name=profile、字段原样搬入。
        with engine.connect() as connection:
            rows = connection.execute(
                sa.text(
                    "SELECT name, profile, is_template, base_version, revision, schema_version,"
                    " created_by FROM pipe_pipeline ORDER BY profile"
                )
            ).fetchall()
        assert [(r[0], r[1], r[2], r[3], r[4], r[5], r[6]) for r in rows] == [
            ("canary", "canary", False, 5, 2, 2, "ops.zhang"),
            ("prod", "prod", False, 3, 7, 2, "ops.zhang"),
        ]
    finally:
        engine.dispose()


def test_downgrade_to_0035_drops_pipe_pipeline(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'mig.db'}"
    _upgrade(monkeypatch, url)
    monkeypatch.setattr(database, "database_url", url)
    command.downgrade(_config(), "0035_drop_cfg_release")

    engine = sa.create_engine(url)
    try:
        insp = sa.inspect(engine)
        assert TABLE not in set(insp.get_table_names())
        cfg_columns = {c["name"] for c in insp.get_columns("cfg_version")}
        assert not CFG_VERSION_NEW_COLUMNS & cfg_columns
    finally:
        engine.dispose()
