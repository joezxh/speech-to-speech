from __future__ import annotations

import pytest

from app.config import _schema
from app.config._store import SOURCE_DB, SOURCE_ENV, SOURCE_FILE, ConfigStore


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    _schema.invalidate()
    monkeypatch.setattr(_schema, "catalog_path", lambda: None)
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
            source_priority=["db", "env", "default"],
            effect="hot",
            exposure="basic",
        )
    )
    db_session.commit()


def test_all_three_tiers_absent_uses_env(db_session, monkeypatch):
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    _add_console_row(db_session)
    store = _store({"console": {"lb_mode": "env_default"}}, db_session)

    value, source = store.get_raw("console.lb_mode")
    assert (value, source) == ("env_default", SOURCE_ENV)


def test_file_tier_beats_env(db_session, monkeypatch):
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    _add_console_row(db_session)
    monkeypatch.setattr(_schema, "file_default", lambda key: "file_default")
    store = _store({"console": {"lb_mode": "env_default"}}, db_session)

    value, source = store.get_raw("console.lb_mode")
    assert (value, source) == ("file_default", SOURCE_FILE)


def test_db_tier_beats_file(db_session, monkeypatch):
    from app.models.cfg_config import CfgConfig

    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    _add_console_row(db_session)
    monkeypatch.setattr(_schema, "file_default", lambda key: "file_default")
    db_session.add(CfgConfig(config_key="console.lb_mode", value="db_value"))
    db_session.commit()
    store = _store({"console": {"lb_mode": "env_default"}}, db_session)

    value, source = store.get_raw("console.lb_mode")
    assert (value, source) == ("db_value", SOURCE_DB)


def test_invalid_db_value_falls_to_file(db_session, monkeypatch):
    from app.models.cfg_config import CfgConfig

    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    _add_console_row(db_session, choices=["round_robin", "least_conn"])
    monkeypatch.setattr(_schema, "file_default", lambda key: "round_robin")
    db_session.add(CfgConfig(config_key="console.lb_mode", value="not_in_choices"))
    db_session.commit()
    store = _store({"console": {"lb_mode": "least_conn"}}, db_session)

    assert store.get("console.lb_mode") == "round_robin"
    assert store.source("console.lb_mode") == SOURCE_DB


def test_invalid_file_value_falls_to_env(db_session, monkeypatch):
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    _add_console_row(db_session, choices=["round_robin"])
    monkeypatch.setattr(_schema, "file_default", lambda key: "bogus")
    store = _store({"console": {"lb_mode": "round_robin"}}, db_session)

    assert store.get("console.lb_mode") == "round_robin"


def test_snapshot_reports_three_sources(db_session, monkeypatch):
    from app.models.cfg_config import CfgConfig

    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    _add_console_row(db_session, name="lb_mode")
    _add_console_row(db_session, name="lb_upstream_timeout_s", env="LB_TIMEOUT")
    monkeypatch.setattr(
        _schema,
        "file_default",
        lambda key: "file_default" if key == "console.lb_upstream_timeout_s" else None,
    )
    db_session.add(CfgConfig(config_key="console.lb_mode", value="db_value"))
    db_session.commit()
    store = _store({"console": {"lb_mode": "e", "lb_upstream_timeout_s": "e2"}}, db_session)

    sources = {row["key"]: row["source"] for row in store.snapshot()}
    assert sources["console.lb_mode"] == SOURCE_DB
    assert sources["console.lb_upstream_timeout_s"] == SOURCE_FILE


def test_source_summary_values(db_session, monkeypatch):
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    _add_console_row(db_session)
    monkeypatch.setattr(_schema, "file_default", lambda key: None)
    store = _store({"console": {"lb_mode": "e"}}, db_session)
    assert store.source_summary() == SOURCE_ENV

    monkeypatch.setattr(_schema, "file_default", lambda key: "f")
    store.invalidate()
    assert store.source_summary() == SOURCE_FILE

    from app.models.cfg_config import CfgConfig

    db_session.add(CfgConfig(config_key="console.lb_mode", value="d"))
    db_session.commit()
    store.invalidate()
    assert store.source_summary() == SOURCE_DB


def test_unregistered_key_raises(db_session, monkeypatch):
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    store = _store({}, db_session)
    with pytest.raises(KeyError):
        store.get("console.nope")
