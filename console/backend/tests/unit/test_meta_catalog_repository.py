from __future__ import annotations

from datetime import datetime, timezone

from app.models.meta_catalog import MetaCatalogConsoleEntry, MetaCatalogEntry
from app.repositories.meta_catalog_repository import MetaCatalogRepository

MODEL_BY_SOURCE = {
    "parameters": MetaCatalogEntry,
    "console": MetaCatalogConsoleEntry,
}


def _seed(db_session, source="parameters", **kw):
    model = MODEL_BY_SOURCE[source]
    base = dict(stage="llm", name="model_name", param_type="string", effect="hot", exposure="basic")
    if source == "console":
        base.update(env_name="LB_MODE", stage="console", name="lb_mode")
    base.update(kw)
    row = model(**base)
    db_session.add(row)
    db_session.commit()
    return row


def test_list_excludes_soft_deleted(db_session):
    live = _seed(db_session, name="a")
    dead = _seed(db_session, name="b")
    dead.is_deleted = True
    db_session.commit()

    repo = MetaCatalogRepository(db_session, "parameters")
    assert [r.id for r in repo.list()] == [live.id]
    assert {r.id for r in repo.list(include_deleted=True)} == {live.id, dead.id}


def test_filter_by_stage_backend_exposure(db_session):
    _seed(db_session, stage="llm", name="a", backend="qwen3", exposure="basic")
    _seed(db_session, stage="tts", name="b", backend="voxcpm2", exposure="expert")
    repo = MetaCatalogRepository(db_session, "parameters")

    assert len(repo.list(stage="llm")) == 1
    assert len(repo.list(backend="voxcpm2")) == 1
    assert len(repo.list(exposure="basic")) == 1


def test_search_matches_name_what_source_ref(db_session):
    _seed(db_session, name="model_name", what="模型名", source_ref="api/llm.py:LLMConfig.model")
    _seed(db_session, name="other", what="无关", source_ref="api/tts.py:TTSConfig.rate")
    repo = MetaCatalogRepository(db_session, "parameters")

    assert len(repo.list(q="model")) == 1
    assert len(repo.list(q="模型")) == 1
    assert len(repo.list(q="tts.py")) == 1
    assert len(repo.list(q="不存在")) == 0


def test_count_matches_list_filters(db_session):
    for i in range(5):
        _seed(db_session, name=f"p{i}")
    repo = MetaCatalogRepository(db_session, "parameters")
    assert repo.count() == 5
    assert repo.count(stage="llm") == 5
    assert repo.count(stage="tts") == 0


def test_find_conflict_ignores_self_and_deleted(db_session):
    row = _seed(db_session, stage="llm", name="model_name", backend="qwen3")
    repo = MetaCatalogRepository(db_session, "parameters")

    assert repo.find_conflict(stage="llm", backend="qwen3", name="model_name", exclude_id=row.id) is None

    other = repo.find_conflict(stage="llm", backend="responses-api", name="model_name", exclude_id=row.id)
    assert other is None  # backend 不同不冲突


def test_find_conflict_detects_soft_deleted(db_session):
    row = _seed(db_session, stage="llm", name="model_name", backend="qwen3")
    row.is_deleted = True
    db_session.commit()
    repo = MetaCatalogRepository(db_session, "parameters")

    conflict = repo.find_conflict(stage="llm", backend="qwen3", name="model_name")
    assert conflict is not None
    assert conflict.is_deleted is True


def test_soft_delete_and_restore(db_session):
    row = _seed(db_session)
    repo = MetaCatalogRepository(db_session, "parameters")

    repo.soft_delete(row)
    assert row.is_deleted is True
    assert isinstance(row.deleted_at, datetime)

    repo.restore(row)
    assert row.is_deleted is False
    assert row.deleted_at is None


def test_console_source_uses_console_model(db_session):
    row = _seed(db_session, source="console")
    repo = MetaCatalogRepository(db_session, "console")
    assert repo.model is MetaCatalogConsoleEntry
    assert repo.get(row.id) is not None
    assert repo.find_conflict(stage="console", backend=None, name="lb_mode", exclude_id=row.id) is None
