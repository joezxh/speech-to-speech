"""管线模板 CRUD + 统一管线表行端点（设计 2026-12-01 §5.3 / 计划 Task 3）。

覆盖：CRUD 全链、name 冲突 409、revision CAS 409、校验降级 mode 透传、
删除守卫（任何状态 cfg_version 引用拒绝 + 引用明细）、operator 权限边界、
GET /pipeline/pipelines 行列表与详情。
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
from app.services.auth_service import hash_password, throttle

V2_DOC = {
    "schema_version": 2,
    "pipelines": {"prod": {"num_pipelines": 1, "stages": {}}},
    "blocks": {
        "b": {"kind": "shared", "backend": "mock", "settings": {"unknown_key": 1}}
    },
    "nodes": {"vad": {"type": "vad", "backend": "mock", "enabled": True}},
}
TEMPLATE_URL = "/api/v1/pipeline/templates"
ROWS_URL = "/api/v1/pipeline/pipelines"


@pytest.fixture
def client(db_session, monkeypatch, tmp_path):
    from app.services import pipe_validate_service

    config = tmp_path / "config"
    config.mkdir()
    monkeypatch.setattr(console_settings, "param_config_dir", str(config))
    # 模板校验走真实三级降级：引擎不可达 → structural。
    monkeypatch.setattr(
        pipe_validate_service,
        "get_catalog",
        lambda: {"engine_version": "test", "node_types": [], "backends": [], "constraints": []},
    )

    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))

    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    throttle._hits.clear()
    BasUserRepository(db_session).create("alice", hash_password("correct-horse"), "admin")
    BasUserRepository(db_session).create("bob", hash_password("correct-horse"), "operator")
    return TestClient(app)


def _auth(client, username="alice"):
    tokens = client.post(
        "/api/v1/auth/login", json={"username": username, "password": "correct-horse"}
    ).json()["data"]
    return {"Authorization": f"Bearer {tokens['accessToken']}"}


def test_template_crud_roundtrip(client):
    h = _auth(client)
    created = client.post(
        TEMPLATE_URL,
        json={"name": "baseline-v2", "description": "prod baseline", "document": V2_DOC},
        headers=h,
    )
    assert created.status_code == 200
    body = created.json()["data"]
    assert body["name"] == "baseline-v2"
    assert body["schemaVersion"] == 2
    assert body["nodeCount"] == 2
    assert body["usage"]["referencedVersions"] == 0
    assert body["usage"]["machineCount"] == 0

    got = client.get(f"{TEMPLATE_URL}/{body['id']}", headers=h).json()["data"]
    assert got["document"]["schema_version"] == 2

    updated = client.put(
        f"{TEMPLATE_URL}/{body['id']}",
        json={"name": "baseline-v2", "description": "renamed", "document": V2_DOC, "revision": 1},
        headers=h,
    )
    assert updated.json()["data"]["revision"] == 2
    assert updated.json()["data"]["description"] == "renamed"


def test_template_name_conflict_409(client):
    h = _auth(client)
    client.post(TEMPLATE_URL, json={"name": "dup", "document": V2_DOC}, headers=h)
    dup = client.post(TEMPLATE_URL, json={"name": "dup", "document": V2_DOC}, headers=h)
    assert dup.status_code == 409
    assert dup.json()["code"] == "name_conflict"


def test_template_revision_cas_409(client):
    h = _auth(client)
    body = client.post(TEMPLATE_URL, json={"name": "cas", "document": V2_DOC}, headers=h).json()["data"]
    stale = client.put(
        f"{TEMPLATE_URL}/{body['id']}",
        json={"name": "cas", "document": V2_DOC, "revision": 99},
        headers=h,
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "revision_conflict"


def test_template_validate_degrades_to_structural(client):
    h = _auth(client)
    result = client.post(f"{TEMPLATE_URL}/validate", json={"document": V2_DOC}, headers=h)
    assert result.status_code == 200
    data = result.json()["data"]
    # 引擎不可达时降级：runtime（进程内 introspection 可用）或 structural（仅结构）。
    assert data["mode"] in ("runtime", "structural")
    assert data["profileUsed"] == "prod"


def test_template_delete_guard_blocks_when_referenced(client, db_session):
    h = _auth(client)
    body = client.post(TEMPLATE_URL, json={"name": "used", "document": V2_DOC}, headers=h).json()["data"]
    db_session.add(
        CfgVersion(
            profile="prod",
            version=1,
            status="live",
            source_template_id=body["id"],
        )
    )
    db_session.commit()

    blocked = client.delete(f"{TEMPLATE_URL}/{body['id']}", headers=h)
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "template_in_use"
    # ApiError.detail 是 list[dict]：引用明细 + 解除指引在首元素。
    detail = blocked.json()["detail"][0]
    versions = detail["versions"]
    assert "release new versions" in detail["guide"]
    assert versions == [{"version": 1, "profile": "prod", "status": "live"}]
    assert db_session.query(PipePipeline).count() >= 1

    db_session.query(CfgVersion).filter(CfgVersion.source_template_id == body["id"]).delete()
    db_session.commit()
    freed = client.delete(f"{TEMPLATE_URL}/{body['id']}", headers=h)
    assert freed.status_code == 200
    assert freed.json()["data"]["deleted"] == body["id"]


def test_operator_can_query_but_not_write(client):
    q = _auth(client, "bob")
    assert client.get(TEMPLATE_URL, headers=q).status_code == 200
    denied = client.post(TEMPLATE_URL, json={"name": "nope", "document": V2_DOC}, headers=q)
    assert denied.status_code == 403


def test_pipeline_rows_list_and_detail(client, db_session):
    h = _auth(client)
    db_session.add(
        PipePipeline(
            name="prod",
            profile="prod",
            is_template=False,
            schema_version=2,
            revision=3,
            document=V2_DOC,
            created_by="seed",
            updated_by="seed",
        )
    )
    db_session.add(
        PipePipeline(
            name="tpl",
            description="template row",
            is_template=True,
            schema_version=2,
            revision=1,
            document=V2_DOC,
            created_by="seed",
            updated_by="seed",
        )
    )
    db_session.add(
        CfgVersion(profile="prod", version=7, status="live", yaml_text="", yaml_sha256="")
    )
    db_session.commit()

    rows = client.get(ROWS_URL, headers=h).json()["data"]
    assert [r["profile"] for r in rows] == ["prod"]
    row = rows[0]
    assert row["published"]["version"] == 7
    assert row["published"]["status"] == "live"
    assert row["nodeCount"] == 2
    assert row["revision"] == 3

    detail = client.get(f"{ROWS_URL}/{row['id']}", headers=h).json()["data"]
    assert detail["document"]["schema_version"] == 2

    missing = client.get(f"{ROWS_URL}/99999", headers=h)
    assert missing.status_code == 404
