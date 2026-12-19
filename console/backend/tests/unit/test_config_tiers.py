"""配置值链路：db → env 两级（2026-12-17 起目录文件一级已移除）。"""

from __future__ import annotations

import pytest

from app.config import _schema
from app.config._store import SOURCE_DB, SOURCE_ENV, ConfigStore


@pytest.fixture(autouse=True)
def _reset():
    _schema.invalidate()
    yield
    _schema.invalidate()


def _store(defaults, session):
    return ConfigStore(defaults, session_factory=lambda: session)


def _add_console_row(db_session, name="lb_mode", env="LB_MODE", choices=None):
    from app.models.meta_catalog import MetaCatalogConsoleEntry

    db_session.add(
        MetaCatalogConsoleEntry(
            stage="console",
            name=name,
            env_name=env,
            param_type="string",
            choices_json=choices or [],
            source_priority=["db", "env"],
            effect="hot",
            exposure="basic",
        )
    )
    db_session.commit()


def _use(db_session, monkeypatch):
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))


def test_db_absent_uses_env(db_session, monkeypatch):
    _use(db_session, monkeypatch)
    _add_console_row(db_session)
    store = _store({"console": {"lb_mode": "env_default"}}, db_session)

    value, source = store.get_raw("console.lb_mode")
    assert (value, source) == ("env_default", SOURCE_ENV)


def test_db_tier_beats_env(db_session, monkeypatch):
    from app.models.cfg_config import CfgConfig

    _use(db_session, monkeypatch)
    _add_console_row(db_session)
    db_session.add(CfgConfig(config_key="console.lb_mode", value="db_value"))
    db_session.commit()
    store = _store({"console": {"lb_mode": "env_default"}}, db_session)

    value, source = store.get_raw("console.lb_mode")
    assert (value, source) == ("db_value", SOURCE_DB)


def test_invalid_db_value_falls_to_env(db_session, monkeypatch):
    from app.models.cfg_config import CfgConfig

    _use(db_session, monkeypatch)
    _add_console_row(db_session, choices=["round_robin", "least_conn"])
    db_session.add(CfgConfig(config_key="console.lb_mode", value="not_in_choices"))
    db_session.commit()
    store = _store({"console": {"lb_mode": "least_conn"}}, db_session)

    assert store.get("console.lb_mode") == "least_conn"


def test_snapshot_reports_two_sources(db_session, monkeypatch):
    from app.models.cfg_config import CfgConfig

    _use(db_session, monkeypatch)
    _add_console_row(db_session, name="lb_mode")
    _add_console_row(db_session, name="lb_upstream_timeout_s", env="LB_TIMEOUT")
    db_session.add(CfgConfig(config_key="console.lb_mode", value="db_value"))
    db_session.commit()
    store = _store({"console": {"lb_mode": "e", "lb_upstream_timeout_s": "e2"}}, db_session)

    sources = {row["key"]: row["source"] for row in store.snapshot()}
    assert sources["console.lb_mode"] == SOURCE_DB
    assert sources["console.lb_upstream_timeout_s"] == SOURCE_ENV


def test_source_summary_values(db_session, monkeypatch):
    _use(db_session, monkeypatch)
    _add_console_row(db_session)
    store = _store({"console": {"lb_mode": "e"}}, db_session)
    assert store.source_summary() == SOURCE_ENV

    from app.models.cfg_config import CfgConfig

    db_session.add(CfgConfig(config_key="console.lb_mode", value="d"))
    db_session.commit()
    store.invalidate()
    assert store.source_summary() == SOURCE_DB


def test_unregistered_key_raises(db_session, monkeypatch):
    _use(db_session, monkeypatch)
    _add_console_row(db_session)
    store = _store({}, db_session)
    with pytest.raises(KeyError):
        store.get("console.nope")
