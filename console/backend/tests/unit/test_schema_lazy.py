from __future__ import annotations

import time
from pathlib import Path

import pytest

from app.config import _schema

# console/backend/tests/unit/test_schema_lazy.py → 仓库根
REPO_ROOT = Path(__file__).resolve().parents[4]
CATALOG_YAML = REPO_ROOT / "docs" / "scene" / "parameter-catalog.yaml"


@pytest.fixture(autouse=True)
def _reset_cache():
    _schema.invalidate()
    yield
    _schema.invalidate()


def _console_row(stage="console", name="lb_mode", env="LB_MODE"):
    from app.models.meta_catalog import MetaCatalogConsoleEntry

    return MetaCatalogConsoleEntry(
        stage=stage,
        name=name,
        env_name=env,
        param_type="string",
        choices_json=[],
        source_priority=["db", "env", "default"],
        effect="hot",
        exposure="basic",
    )


def test_db_rows_win_over_file(monkeypatch, db_session):
    db_session.add(_console_row(name="lb_mode", env="LB_MODE"))
    db_session.commit()
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))

    keys = {item.key for item in _schema.items()}
    assert "console.lb_mode" in keys
    assert _schema.catalog_source() == "db"


def test_empty_table_falls_back_to_file(monkeypatch, db_session):
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    monkeypatch.setattr(_schema, "catalog_path", lambda: CATALOG_YAML)

    items = _schema.items()
    assert _schema.catalog_source() == "file"
    assert len(items) > 0


def test_db_error_falls_back_to_file(monkeypatch):
    def boom():
        raise RuntimeError("db down")

    monkeypatch.setattr(_schema, "_default_session_factory", lambda: boom)
    monkeypatch.setattr(_schema, "catalog_path", lambda: CATALOG_YAML)

    assert _schema.catalog_source() == "file"
    assert _schema.catalog_ok() is True


def test_db_and_file_both_unavailable(monkeypatch):
    def boom():
        raise RuntimeError("db down")

    monkeypatch.setattr(_schema, "_default_session_factory", lambda: boom)
    monkeypatch.setattr(_schema, "catalog_path", lambda: None)

    assert _schema.items() == ()
    assert _schema.catalog_ok() is False
    assert _schema.catalog_source() == "none"
    assert _schema.item_by_key("console.lb_mode") is None


def test_ttl_expiry_reloads(monkeypatch, db_session):
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    monkeypatch.setattr(_schema, "catalog_path", lambda: None)
    monkeypatch.setattr(_schema, "_TTL_S", 0.05)

    assert _schema.items() == ()
    db_session.add(_console_row())
    db_session.commit()

    time.sleep(0.1)
    assert {item.key for item in _schema.items()} == {"console.lb_mode"}


def test_invalidate_reloads_immediately(monkeypatch, db_session):
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    monkeypatch.setattr(_schema, "catalog_path", lambda: None)

    assert _schema.items() == ()
    db_session.add(_console_row())
    db_session.commit()

    _schema.invalidate()
    assert {item.key for item in _schema.items()} == {"console.lb_mode"}


def test_item_by_key_contract_unchanged(monkeypatch, db_session):
    db_session.add(_console_row())
    db_session.commit()
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))

    item = _schema.item_by_key("console.lb_mode")
    assert item is not None
    assert item.section == "console"
    assert item.attr == "lb_mode"
    assert item.env == "LB_MODE"
    assert item.value_type == "str"
    assert item.hot is True
    assert _schema.item_for("console", "lb_mode") is item
    assert [i.key for i in _schema.items_for_section("console")] == ["console.lb_mode"]
    assert _schema.coerce(item, "round_robin") == "round_robin"
    assert _schema.render(item, "x") == "x"


def test_file_default_returns_none_when_yaml_has_no_default(monkeypatch):
    """console_parameters 段当前没有 default 字段，所以 file_default 应返回 None。"""
    monkeypatch.setattr(_schema, "catalog_path", lambda: CATALOG_YAML)
    _schema.invalidate()
    assert _schema.file_default("console.lb_mode") is None
    assert _schema.file_default("console.does_not_exist") is None


def test_file_default_reads_default_when_present(monkeypatch):
    """YAML 里有 default 时，file_default 应返回其字符串形态。"""
    monkeypatch.setattr(
        _schema,
        "_entries",
        lambda path: [
            {"stage": "console", "name": "lb_mode", "default": "round_robin"},
            {"stage": "console", "name": "probe_enabled", "default": True},
            {"stage": "console", "name": "tags", "default": ["a", "b"]},
            {"stage": "console", "name": "no_default"},
        ],
    )
    monkeypatch.setattr(_schema, "catalog_path", lambda: CATALOG_YAML)
    _schema.invalidate()

    assert _schema.file_default("console.lb_mode") == "round_robin"
    assert _schema.file_default("console.probe_enabled") == "true"
    assert _schema.file_default("console.tags") == '["a", "b"]'
    assert _schema.file_default("console.no_default") is None
