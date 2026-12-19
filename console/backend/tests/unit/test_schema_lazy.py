"""配置登记表的加载语义：唯一来源 DB、fail-closed、TTL 与显式失效。

2026-12-17 起登记表不再读盘上的 parameter-catalog.yaml：表完全空或读库失败一律
抛 `SchemaNotSeeded`；表有行但全部软删 → 整表采用 DB（登记表为空）。
"""

from __future__ import annotations

import time

import pytest

from app.config import _schema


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
        source_priority=["db", "env"],
        effect="hot",
        exposure="basic",
    )


def _use(db_session, monkeypatch):
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))


def test_db_rows_are_the_only_source(monkeypatch, db_session):
    db_session.add(_console_row(name="lb_mode", env="LB_MODE"))
    db_session.commit()
    _use(db_session, monkeypatch)

    keys = {item.key for item in _schema.items()}
    assert "console.lb_mode" in keys
    assert _schema.catalog_source() == "db"


def test_empty_table_is_fail_closed(monkeypatch, db_session):
    """表完全空 = 未播种：没有可回退的目录文件，必须显式失败。"""
    _use(db_session, monkeypatch)

    with pytest.raises(_schema.SchemaNotSeeded):
        _schema.items()


def test_db_error_is_fail_closed(monkeypatch):
    def boom():
        raise RuntimeError("db down")

    monkeypatch.setattr(_schema, "_default_session_factory", lambda: boom)

    with pytest.raises(_schema.SchemaNotSeeded):
        _schema.items()
    with pytest.raises(_schema.SchemaNotSeeded):
        _schema.catalog_ok()
    with pytest.raises(_schema.SchemaNotSeeded):
        _schema.item_by_key("console.lb_mode")


def test_ttl_expiry_reloads(monkeypatch, db_session):
    _use(db_session, monkeypatch)
    monkeypatch.setattr(_schema, "_TTL_S", 0.05)

    # 空表先 fail-closed；补一行后 TTL 过期应重新读到。
    with pytest.raises(_schema.SchemaNotSeeded):
        _schema.items()
    db_session.add(_console_row())
    db_session.commit()

    time.sleep(0.1)
    assert {item.key for item in _schema.items()} == {"console.lb_mode"}


def test_invalidate_reloads_immediately(monkeypatch, db_session):
    _use(db_session, monkeypatch)

    with pytest.raises(_schema.SchemaNotSeeded):
        _schema.items()
    db_session.add(_console_row())
    db_session.commit()

    _schema.invalidate()
    assert {item.key for item in _schema.items()} == {"console.lb_mode"}


def test_item_by_key_contract_unchanged(monkeypatch, db_session):
    db_session.add(_console_row())
    db_session.commit()
    _use(db_session, monkeypatch)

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


def test_soft_deleted_row_does_not_resurrect(monkeypatch, db_session):
    """DB 有行但全部软删 → 整表采用 DB（登记表为空），配置面整体退回 env。"""
    row = _console_row(name="lb_mode", env="LB_MODE")
    row.is_deleted = True
    db_session.add(row)
    db_session.commit()
    _use(db_session, monkeypatch)

    assert _schema.catalog_source() == "db"
    assert _schema.item_by_key("console.lb_mode") is None
    assert _schema.items() == ()
    assert _schema.catalog_ok() is False


def test_ttl_actually_caches_within_window(monkeypatch, db_session):
    """TTL 窗口内必须命中缓存，不能每次都重载。"""
    _use(db_session, monkeypatch)
    monkeypatch.setattr(_schema, "_TTL_S", 10.0)

    db_session.add(_console_row())
    db_session.commit()
    first = {item.key for item in _schema.items()}

    # 库里再补一行但 TTL 未过期 → 仍返回旧缓存。
    db_session.add(_console_row(name="probe_enabled", env="PROBE_ENABLED"))
    db_session.commit()
    assert {item.key for item in _schema.items()} == first
