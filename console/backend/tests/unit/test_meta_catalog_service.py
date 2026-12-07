from __future__ import annotations

import pytest

from app.schemas.meta_catalog import ConsoleEntryRequest, ParametersEntryRequest
from app.services import meta_catalog_service
from app.services.meta_catalog_service import MetaCatalogError


def _params_payload(**kw):
    base = dict(
        stage="llm",
        name="model_name",
        backend="qwen3",
        param_type="string",
        effect="hot",
        exposure="basic",
    )
    base.update(kw)
    return ParametersEntryRequest(**base)


def _console_payload(**kw):
    base = dict(
        stage="console",
        name="lb_mode",
        env_name="LB_MODE",
        param_type="string",
        effect="hot",
        exposure="basic",
    )
    base.update(kw)
    return ConsoleEntryRequest(**base)


def test_create_parameters_entry(db_session):
    row = meta_catalog_service.create(db_session, "parameters", _params_payload())
    assert row.id is not None
    assert row.key == "llm.model_name"
    assert row.catalog_version == "s2s-parameter-catalog-v1"
    assert row.is_deleted is False


def test_create_rejects_duplicate(db_session):
    meta_catalog_service.create(db_session, "parameters", _params_payload())
    with pytest.raises(MetaCatalogError) as exc:
        meta_catalog_service.create(db_session, "parameters", _params_payload())
    assert "已存在" in str(exc.value)


def test_create_conflict_with_soft_deleted_offers_restore(db_session):
    row = meta_catalog_service.create(db_session, "parameters", _params_payload())
    meta_catalog_service.soft_delete(db_session, "parameters", row.id)
    with pytest.raises(MetaCatalogError) as exc:
        meta_catalog_service.create(db_session, "parameters", _params_payload())
    assert "可恢复" in str(exc.value)


def test_same_name_different_backend_allowed(db_session):
    meta_catalog_service.create(db_session, "parameters", _params_payload(backend="qwen3"))
    row = meta_catalog_service.create(db_session, "parameters", _params_payload(backend="responses-api"))
    assert row.backend == "responses-api"


def test_update_entry(db_session):
    row = meta_catalog_service.create(db_session, "parameters", _params_payload())
    updated = meta_catalog_service.update(
        db_session, "parameters", row.id, _params_payload(what="改过了", exposure="expert")
    )
    assert updated.what == "改过了"
    assert updated.exposure == "expert"


def test_update_missing_raises(db_session):
    with pytest.raises(MetaCatalogError) as exc:
        meta_catalog_service.update(db_session, "parameters", 9999, _params_payload())
    assert "不存在" in str(exc.value)


def test_soft_delete_and_restore(db_session):
    row = meta_catalog_service.create(db_session, "parameters", _params_payload())
    meta_catalog_service.soft_delete(db_session, "parameters", row.id)
    assert meta_catalog_service.get(db_session, "parameters", row.id).is_deleted is True

    meta_catalog_service.restore(db_session, "parameters", row.id)
    assert meta_catalog_service.get(db_session, "parameters", row.id).is_deleted is False


def test_console_requires_env_name(db_session):
    with pytest.raises(ValueError):
        _console_payload(env_name="")


def test_list_pagination(db_session):
    for i in range(7):
        meta_catalog_service.create(db_session, "parameters", _params_payload(name=f"p{i}"))
    page = meta_catalog_service.list_page(db_session, "parameters", page=1, page_size=3)
    assert page["total"] == 7
    assert len(page["items"]) == 3
    assert page["page"] == 1
    assert page["pageSize"] == 3


def test_export_yaml_round_trip(db_session):
    meta_catalog_service.create(db_session, "parameters", _params_payload())
    text = meta_catalog_service.export_yaml(db_session, "parameters")
    assert "schema: s2s-parameter-catalog-v1" in text
    assert "model_name" in text
    assert "parameters:" in text


def test_export_yaml_both_sections(db_session):
    meta_catalog_service.create(db_session, "parameters", _params_payload())
    meta_catalog_service.create(db_session, "console", _console_payload())
    text = meta_catalog_service.export_yaml(db_session, None)
    assert "parameters:" in text
    assert "console_parameters:" in text


def test_write_invalidates_caches(db_session, monkeypatch):
    calls = []
    from app.config import _schema
    from app.services import catalog_service

    monkeypatch.setattr(_schema, "invalidate", lambda: calls.append("schema"))
    monkeypatch.setattr(catalog_service, "invalidate", lambda: calls.append("catalog"))

    meta_catalog_service.create(db_session, "parameters", _params_payload())
    assert calls == ["schema", "catalog"]
