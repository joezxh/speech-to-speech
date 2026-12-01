"""publish 溯源透传（设计 2026-12-01 §5.3/§5.6 / 计划 Task 5）。

走完整 PUT draft → 挂模板 → publish 链，断言 cfg_version 落
source_pipeline_id / source_template_id / spec_hash（与引擎同算法）。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import console as console_settings
from app.db.database import get_db
from app.main import create_app
from app.models.cfg_version import CfgVersion
from app.models.pipe_pipeline import PipePipeline
from app.repositories.bas_user_repository import BasUserRepository
from app.services import publish_flow_service
from app.services.auth_service import hash_password, throttle

BASE_YAML = "schema_version: 1\npipelines:\n  prod:\n    num_pipelines: 1\n"
V2_DOC = {
    "schema_version": 2,
    "pipelines": {"prod": {"num_pipelines": 1, "stages": {}}},
    "blocks": {"b": {"kind": "shared", "backend": "mock"}},
    "nodes": {"vad": {"type": "vad", "backend": "mock", "enabled": True}},
}


@pytest.fixture
def client(db_session, monkeypatch, tmp_path):
    from app.services import (
        pipe_diff_service,
        pipe_validate_service,
        pool,
        restart_runner,
    )

    config = tmp_path / "config"
    config.mkdir()
    (config / "prod.yaml").write_text(BASE_YAML, encoding="utf-8")
    monkeypatch.setattr(console_settings, "param_config_dir", str(config))

    monkeypatch.setattr(restart_runner, "restart", lambda: 1.0)
    monkeypatch.setattr(
        pool,
        "wait_healthy",
        lambda expected, timeout=180.0, interval=2.0: pool.HealthResult(
            ok=True,
            reason="ok",
            elapsed_s=1.0,
            attempts=1,
            pool=pool.PoolState(reachable=True, size=1),
        ),
    )
    monkeypatch.setattr(
        pipe_validate_service,
        "validate",
        lambda profile, text, environ=None, mode=None: {
            "ok": True,
            "engine_version": "test",
            "supported_schema": [1, 2],
            "diagnostics": [],
            "mode": "runtime",
        },
    )
    monkeypatch.setattr(
        pipe_diff_service,
        "_call_diff",
        lambda old, new, *, hot_paths=None: {
            "nodes": [],
            "params": [],
            "requires_restart": False,
            "hot_applicable": [],
        },
    )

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


def test_publish_records_source_and_spec_hash(client, db_session):
    h = _auth(client)
    client.put(
        "/api/v1/pipeline/prod/draft",
        json={"document": V2_DOC, "baseVersion": 0},
        headers=h,
    )
    draft_row = db_session.query(PipePipeline).filter(PipePipeline.profile == "prod").one()

    template = PipePipeline(
        name="tpl-src", description="", is_template=True, schema_version=2,
        revision=1, document=V2_DOC, created_by="alice", updated_by="alice",
    )
    db_session.add(template)
    db_session.commit()
    draft_row.template_id = template.id
    db_session.commit()

    resp = client.post("/api/v1/pipeline/prod/publish", json={}, headers=h)
    assert resp.status_code == 200, resp.json()

    version = db_session.query(CfgVersion).order_by(CfgVersion.id.desc()).first()
    assert version.source_pipeline_id == draft_row.id
    assert version.source_template_id == template.id
    assert version.spec_hash == publish_flow_service.spec_hash(version.yaml_text)
    assert len(version.spec_hash) == 64


def test_spec_hash_is_key_order_independent():
    a = publish_flow_service.spec_hash("a: 1\nb: {x: 2}\n")
    b = publish_flow_service.spec_hash("b: {x: 2}\na: 1\n")
    assert a == b
