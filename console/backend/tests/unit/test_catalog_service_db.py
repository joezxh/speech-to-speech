from __future__ import annotations

import pytest

from app.models.meta_catalog import MetaCatalogEntry
from app.services import catalog_service


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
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


def test_db_rows_win(monkeypatch, db_session):
    db_session.add(_row("llm", "model_name", backend="qwen3", default="Qwen/Qwen3.5-4B"))
    db_session.commit()
    monkeypatch.setattr(catalog_service, "_default_session_factory", lambda: (lambda: db_session))

    loaded = catalog_service.load()
    assert loaded.available is True
    assert loaded.path == "db"
    assert [e.key for e in loaded.entries] == ["llm.model_name"]


def test_variant_keys_from_db(monkeypatch, db_session):
    db_session.add(_row("llm", "model_name", backend="qwen3"))
    db_session.add(_row("llm", "model_name", backend="responses-api"))
    db_session.commit()
    monkeypatch.setattr(catalog_service, "_default_session_factory", lambda: (lambda: db_session))

    loaded = catalog_service.load()
    assert loaded.variant_keys == ["llm.model_name"]
    assert len(loaded.entries_for("llm.model_name")) == 2


def test_soft_deleted_rows_excluded(monkeypatch, db_session):
    live = _row("tts", "sample_rate", backend="voxcpm2")
    dead = _row("tts", "chunk_size", backend="voxcpm2")
    dead.is_deleted = True
    db_session.add_all([live, dead])
    db_session.commit()
    monkeypatch.setattr(catalog_service, "_default_session_factory", lambda: (lambda: db_session))

    loaded = catalog_service.load()
    assert [e.key for e in loaded.entries] == ["tts.sample_rate"]


def test_empty_table_falls_back_to_file(monkeypatch, db_session):
    monkeypatch.setattr(catalog_service, "_default_session_factory", lambda: (lambda: db_session))
    monkeypatch.setattr(catalog_service, "default_path", lambda: None)

    loaded = catalog_service.load()
    assert loaded.available is False


def test_db_error_falls_back_to_file(monkeypatch):
    def boom():
        raise RuntimeError("db down")

    monkeypatch.setattr(catalog_service, "_default_session_factory", lambda: boom)
    monkeypatch.setattr(catalog_service, "default_path", lambda: None)

    loaded = catalog_service.load()
    assert loaded.available is False
    assert "db down" not in loaded.hint  # 不把内部异常泄漏给调用方


def test_invalidate_reloads(monkeypatch, db_session):
    monkeypatch.setattr(catalog_service, "_default_session_factory", lambda: (lambda: db_session))
    monkeypatch.setattr(catalog_service, "default_path", lambda: None)

    assert catalog_service.load().available is False
    db_session.add(_row("vad", "min_silence_ms"))
    db_session.commit()
    catalog_service.invalidate()
    assert [e.key for e in catalog_service.load().entries] == ["vad.min_silence_ms"]
