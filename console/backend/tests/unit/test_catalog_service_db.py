"""参数目录读取层：唯一来源 DB、fail-closed、软删过滤与显式失效。"""

from __future__ import annotations

import pytest

from app.models.meta_catalog import MetaCatalogEntry
from app.services import catalog_service


@pytest.fixture(autouse=True)
def _reset():
    catalog_service.invalidate()
    yield
    catalog_service.invalidate()


def _row(stage, name, backend=None, default=None):
    return MetaCatalogEntry(
        stage=stage,
        backend=backend,
        name=name,
        param_type="string",
        default_value=default,
        choices_json=[],
        source_priority=["yaml", "env", "default"],
        effect="startup",
        exposure="basic",
    )


def _use(db_session, monkeypatch):
    monkeypatch.setattr(catalog_service, "_default_session_factory", lambda: (lambda: db_session))


def test_db_rows_win(monkeypatch, db_session):
    db_session.add(_row("llm", "model_name", backend="qwen3", default="Qwen/Qwen3.5-4B"))
    db_session.commit()
    _use(db_session, monkeypatch)

    loaded = catalog_service.load()
    assert loaded.available is True
    assert loaded.path == "db"
    assert [e.key for e in loaded.entries] == ["llm.model_name"]


def test_variant_keys_from_db(monkeypatch, db_session):
    db_session.add(_row("llm", "model_name", backend="qwen3"))
    db_session.add(_row("llm", "model_name", backend="responses-api"))
    db_session.commit()
    _use(db_session, monkeypatch)

    loaded = catalog_service.load()
    assert loaded.variant_keys == ["llm.model_name"]
    assert len(loaded.entries_for("llm.model_name")) == 2


def test_soft_deleted_rows_excluded(monkeypatch, db_session):
    live = _row("tts", "sample_rate", backend="voxcpm2")
    dead = _row("tts", "chunk_size", backend="voxcpm2")
    dead.is_deleted = True
    db_session.add_all([live, dead])
    db_session.commit()
    _use(db_session, monkeypatch)

    loaded = catalog_service.load()
    assert [e.key for e in loaded.entries] == ["tts.sample_rate"]


def test_empty_table_is_fail_closed(monkeypatch, db_session):
    """表完全空 = 未播种：没有目录文件可回退，必须显式失败。"""
    _use(db_session, monkeypatch)

    with pytest.raises(catalog_service.CatalogNotSeeded):
        catalog_service.load()


def test_all_soft_deleted_is_fail_closed(monkeypatch, db_session):
    row = _row("vad", "min_silence_ms")
    row.is_deleted = True
    db_session.add(row)
    db_session.commit()
    _use(db_session, monkeypatch)

    with pytest.raises(catalog_service.CatalogNotSeeded):
        catalog_service.load()


def test_db_error_is_fail_closed(monkeypatch):
    def boom():
        raise RuntimeError("db down")

    monkeypatch.setattr(catalog_service, "_default_session_factory", lambda: boom)

    with pytest.raises(catalog_service.CatalogError):
        catalog_service.load()


def test_invalidate_reloads(monkeypatch, db_session):
    _use(db_session, monkeypatch)

    with pytest.raises(catalog_service.CatalogNotSeeded):
        catalog_service.load()
    db_session.add(_row("vad", "min_silence_ms"))
    db_session.commit()
    catalog_service.invalidate()
    assert [e.key for e in catalog_service.load().entries] == ["vad.min_silence_ms"]
