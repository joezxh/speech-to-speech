"""另存为模板 / 用作草稿（设计 2026-12-01 §5.3 / 计划 Task 4）。

覆盖：save-as-template 复制语义与原行不变、name 冲突、模板行 404；
apply-draft 回填 template_id、schema 不匹配 409；机器回落链 machine_count。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import console as console_settings
from app.db.database import get_db
from app.main import create_app
from app.models.pipe_pipeline import PipePipeline
from app.repositories.bas_user_repository import BasUserRepository
from app.services.auth_service import hash_password, throttle

V2_DOC = {
    "schema_version": 2,
    "pipelines": {"prod": {"num_pipelines": 1, "stages": {}}},
    "blocks": {},
    "nodes": {"vad": {"type": "vad", "backend": "mock", "enabled": True}},
}
ROWS_URL = "/api/v1/pipeline/pipelines"
TEMPLATE_URL = "/api/v1/pipeline/templates"


@pytest.fixture
def client(db_session, monkeypatch, tmp_path):
    config = tmp_path / "config"
    config.mkdir()
    monkeypatch.setattr(console_settings, "param_config_dir", str(config))
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))

    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    throttle._hits.clear()
    BasUserRepository(db_session).create("alice", hash_password("correct-horse"), "admin")
    return TestClient(app)


def _auth(client, username="alice"):
    tokens = client.post(
        "/api/v1/auth/login", json={"username": username, "password": "correct-horse"}
    ).json()["data"]
    return {"Authorization": f"Bearer {tokens['accessToken']}"}


def _seed_rows(db_session):
    prod = PipePipeline(
        name="prod", profile="prod", is_template=False, schema_version=2,
        revision=3, document=V2_DOC, created_by="seed", updated_by="seed",
    )
    legacy = PipePipeline(
        name="legacy", profile="legacy", is_template=False, schema_version=1,
        revision=1, document={"schema_version": 1, "blocks": {}, "nodes": {}},
        created_by="seed", updated_by="seed",
    )
    tpl = PipePipeline(
        name="v1-tpl", description="legacy template", is_template=True, schema_version=1,
        revision=1, document={"schema_version": 1, "blocks": {}, "nodes": {}},
        created_by="seed", updated_by="seed",
    )
    db_session.add_all([prod, legacy, tpl])
    db_session.commit()
    return prod.id, legacy.id, tpl.id


def test_save_as_template_copies_row_and_leaves_source_untouched(client, db_session):
    h = _auth(client)
    prod_id, _, _ = _seed_rows(db_session)

    resp = client.post(
        f"{ROWS_URL}/{prod_id}/save-as-template",
        json={"name": "prod snapshot", "description": "from prod"},
        headers=h,
    )
    assert resp.status_code == 200
    tpl = resp.json()["data"]
    assert tpl["schemaVersion"] == 2
    assert tpl["revision"] == 1
    assert tpl["nodeCount"] == 1

    row = db_session.get(PipePipeline, prod_id)
    assert row.is_template is False
    assert row.template_id is None
    assert row.profile == "prod"
    assert row.document == V2_DOC
    fresh = db_session.get(PipePipeline, tpl["id"])
    assert fresh.is_template is True
    assert fresh.profile is None
    assert fresh.template_id is None


def test_save_as_template_name_conflict_and_template_row_404(client, db_session):
    h = _auth(client)
    prod_id, _, tpl_id = _seed_rows(db_session)

    dup = client.post(f"{ROWS_URL}/{prod_id}/save-as-template", json={"name": "v1-tpl"}, headers=h)
    assert dup.status_code == 409
    assert dup.json()["code"] == "name_conflict"

    not_a_row = client.post(
        f"{ROWS_URL}/{tpl_id}/save-as-template", json={"name": "another"}, headers=h
    )
    assert not_a_row.status_code == 404


def test_apply_draft_links_template_and_schema_mismatch_rejects(client, db_session):
    h = _auth(client)
    prod_id, legacy_id, tpl_id = _seed_rows(db_session)

    ok = client.post(f"{TEMPLATE_URL}/{tpl_id}/apply-draft", json={"profile": "legacy"}, headers=h)
    assert ok.status_code == 200
    row = db_session.get(PipePipeline, legacy_id)
    assert row.template_id == tpl_id
    assert row.document == {"schema_version": 1, "blocks": {}, "nodes": {}}

    # v1 模板 → v2 profile 草稿：schema 不匹配，不原样写入，引导 upgrade。
    mismatch = client.post(f"{TEMPLATE_URL}/{tpl_id}/apply-draft", json={"profile": "prod"}, headers=h)
    assert mismatch.status_code == 409
    assert mismatch.json()["code"] == "schema_mismatch"
    assert db_session.get(PipePipeline, prod_id).template_id is None


def test_machine_count_derives_from_fallback_chain(client, db_session):
    from app.models.bas_machine import BasMachine

    prod_id, _, _ = _seed_rows(db_session)
    db_session.add(BasMachine(machine_id="m-01", profile="prod", state="ok"))
    db_session.add(BasMachine(machine_id="m-02", profile="", state="ok"))
    db_session.commit()

    rows = client.get(ROWS_URL, headers=_auth(client)).json()["data"]
    prod_row = next(r for r in rows if r["id"] == prod_id)
    # m-01 显式 profile=prod；m-02 未设 profile → 回落链默认 prod。
    assert prod_row["machineCount"] == 2
