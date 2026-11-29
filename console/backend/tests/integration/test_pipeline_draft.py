"""Integration tests for the pipeline editor API (M3 Task E).

Covers the draft CRUD + CAS conflict surface, the validate/diff/upgrade/
catalog/graph route wiring, and the publish_document flow (admin gate,
no-draft 404, happy path clears the draft). Heavy engine/runtime seams are
stubbed so the tests assert HTTP contracts, not model loading.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import console as console_settings
from app.db.database import get_db
from app.main import create_app
from app.repositories.user_repository import UserRepository
from app.services.auth_service import hash_password

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "parameter-catalog.min.yaml"
BASE_YAML = "schema_version: 1\npipelines:\n  prod:\n    num_pipelines: 1\n"
V2_DOC = {
    "schema_version": 2,
    "pipelines": {"prod": {"num_pipelines": 1, "stages": {}}},
    "blocks": {"b": {"kind": "shared", "backend": "mock"}},
    "nodes": {"vad": {"type": "vad", "backend": "mock", "enabled": True}},
}
DRAFT_URL = "/api/v1/pipeline/prod/draft"


@pytest.fixture
def client(db_session, monkeypatch, tmp_path):
    from app.services import (
        pipeline_diff_service,
        pipeline_document_service,
        pipeline_validate_service,
        pool,
        restart_runner,
    )

    config = tmp_path / "config"
    config.mkdir()
    (config / "prod.yaml").write_text(BASE_YAML, encoding="utf-8")
    monkeypatch.setattr(console_settings, "param_config_dir", str(config))
    monkeypatch.setattr(console_settings, "param_catalog_path", str(FIXTURE))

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
        pipeline_validate_service,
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
        pipeline_validate_service,
        "get_catalog",
        lambda: {"engine_version": "test", "node_types": [], "backends": [], "constraints": []},
    )
    monkeypatch.setattr(
        pipeline_document_service,
        "upgrade_preview",
        lambda db, profile: {"document": {"schema_version": 2, "nodes": {}}, "changes": [{"type": "noop"}]},
    )
    monkeypatch.setattr(
        pipeline_diff_service,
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
    UserRepository(db_session).create("alice", hash_password("correct-horse"), "admin")
    UserRepository(db_session).create("bob", hash_password("correct-horse"), "operator")
    return TestClient(app)


def _auth(client, username="alice"):
    tokens = client.post(
        "/api/v1/auth/login", json={"username": username, "password": "correct-horse"}
    ).json()["data"]
    return {"Authorization": f"Bearer {tokens['accessToken']}"}


def test_get_draft_returns_base_when_none_stored(client):
    body = client.get(DRAFT_URL, headers=_auth(client)).json()
    assert body["data"]["baseVersion"] == 0
    assert body["data"]["fromDraft"] is False
    assert body["data"]["draftRevision"] is None
    assert body["data"]["document"]["schema_version"] == 1


def test_put_draft_creates_and_bumps_revision(client):
    h = _auth(client)
    first = client.put(DRAFT_URL, json={"document": V2_DOC, "baseVersion": 0}, headers=h).json()["data"]
    assert first["draftRevision"] == 1
    assert first["baseVersion"] == 0

    second = client.put(
        DRAFT_URL,
        json={"document": V2_DOC, "baseVersion": 0, "draftRevision": 1},
        headers=h,
    ).json()["data"]
    assert second["draftRevision"] == 2


def test_put_draft_rejects_stale_base_version(client):
    h = _auth(client)
    client.put(DRAFT_URL, json={"document": V2_DOC, "baseVersion": 0}, headers=h)
    resp = client.put(DRAFT_URL, json={"document": V2_DOC, "baseVersion": 99}, headers=h)
    assert resp.status_code == 409
    assert resp.json()["code"] == "base_version_conflict"


def test_put_draft_revision_conflict(client):
    h = _auth(client)
    client.put(DRAFT_URL, json={"document": V2_DOC, "baseVersion": 0}, headers=h)
    a = client.put(DRAFT_URL, json={"document": V2_DOC, "baseVersion": 0, "draftRevision": 1}, headers=h)
    b = client.put(DRAFT_URL, json={"document": V2_DOC, "baseVersion": 0, "draftRevision": 1}, headers=h)
    assert sorted([a.status_code, b.status_code]) == [200, 409]
    losing = b if b.status_code == 409 else a
    assert losing.json()["code"] == "draft_revision_conflict"


def test_validate_route_passes_mode_through(client):
    body = client.post(
        "/api/v1/pipeline/prod/validate",
        json={"document": V2_DOC},
        headers=_auth(client),
    ).json()
    assert body["data"]["mode"] == "runtime"
    assert body["data"]["ok"] is True


def test_diff_route(client):
    body = client.post(
        "/api/v1/pipeline/prod/diff",
        json={"source": {"document": {"v": 1}}, "target": {"document": {"v": 2}}},
        headers=_auth(client),
    ).json()
    assert body["data"]["requires_restart"] is False
    assert body["data"]["hot_applicable"] == []


def test_upgrade_preview_route(client):
    body = client.post("/api/v1/pipeline/prod/upgrade/preview", headers=_auth(client)).json()
    assert body["data"]["changes"] == [{"type": "noop"}]


def test_catalog_route(client):
    body = client.get("/api/v1/pipeline/catalog", headers=_auth(client)).json()
    assert body["data"]["engine_version"] == "test"


def test_graph_route_503_without_instance(client):
    # No S2S_INTERNAL_TOKEN configured in the test env -> engine unreachable.
    resp = client.get("/api/v1/pipeline/prod/graph", headers=_auth(client))
    assert resp.status_code == 503
    assert resp.json()["code"] == "graph_unavailable"


def test_publish_happy_path_clears_draft(client):
    h = _auth(client)
    client.put(DRAFT_URL, json={"document": V2_DOC, "baseVersion": 0}, headers=h)
    body = client.post(
        "/api/v1/pipeline/prod/publish", json={"note": "ship v2"}, headers=h
    ).json()
    assert body["data"]["status"] == "live"
    assert body["data"]["version"] == 1

    # Publishing consumed the draft.
    after = client.get(DRAFT_URL, headers=h).json()
    assert after["data"]["fromDraft"] is False
    assert after["data"]["draftRevision"] is None


def test_publish_stale_base_version_is_409(client, db_session):
    h = _auth(client)
    # Simulate the live version moving after the draft was opened: plant a draft
    # whose base_version points at a now-dead live version.
    from app.repositories.pipeline_draft_repository import PipelineDraftRepository

    client.put(DRAFT_URL, json={"document": V2_DOC, "baseVersion": 0}, headers=h)
    draft = PipelineDraftRepository(db_session).get("prod")
    PipelineDraftRepository(db_session).update_if_revision(
        "prod", draft.revision, base_version=42, schema_version=2, document=V2_DOC, actor="alice"
    )
    resp = client.post("/api/v1/pipeline/prod/publish", json={}, headers=h)
    assert resp.status_code == 409
    assert resp.json()["code"] == "base_version_conflict"


def test_operator_cannot_publish(client):
    resp = client.post("/api/v1/pipeline/prod/publish", json={}, headers=_auth(client, username="bob"))
    assert resp.status_code == 403
    assert resp.json()["code"] == "forbidden"


def test_publish_no_draft_is_404(client):
    resp = client.post("/api/v1/pipeline/prod/publish", json={}, headers=_auth(client))
    assert resp.status_code == 404
    assert resp.json()["code"] == "no_draft"


def test_discard_requires_admin(client):
    h = _auth(client)
    client.put(DRAFT_URL, json={"document": V2_DOC, "baseVersion": 0}, headers=h)
    bob = client.post("/api/v1/pipeline/prod/draft/discard", headers=_auth(client, username="bob"))
    assert bob.status_code == 403

    alice = client.post("/api/v1/pipeline/prod/draft/discard", headers=h)
    assert alice.status_code == 200
    assert alice.json()["data"]["discarded"] is True

    after = client.get(DRAFT_URL, headers=h).json()
    assert after["data"]["fromDraft"] is False


def test_merge_param_folds_patch_and_clears_param_draft(client, db_session):
    from app.models.param_audit import ParamAudit
    from app.repositories.draft_repository import DraftRepository
    from app.repositories.pipeline_draft_repository import PipelineDraftRepository

    h = _auth(client)
    # Seed a pending param draft with a dotted patch against the v1 base yaml.
    DraftRepository(db_session).put(
        "prod", base_version=0, patch={"pipelines.prod.num_pipelines": 4}, actor="alice"
    )

    body = client.post(
        "/api/v1/pipeline/draft/merge-param", json={"profile": "prod"}, headers=h
    ).json()["data"]
    assert body["merged"] is True
    assert body["document"]["pipelines"]["prod"]["num_pipelines"] == 4
    assert body["baseVersion"] == 0
    assert body["draftRevision"] == 1

    # param_draft dropped atomically; pipeline_draft now holds the merged doc.
    assert DraftRepository(db_session).get("prod") is None
    pd = PipelineDraftRepository(db_session).get("prod")
    assert pd is not None
    assert pd.document["pipelines"]["prod"]["num_pipelines"] == 4

    audit = db_session.query(ParamAudit).filter(ParamAudit.action == "draft.merge_param").one()
    assert audit.profile == "prod"
    assert body["auditId"] == audit.id


def test_merge_param_no_draft_returns_merged_false(client, db_session):
    from app.models.param_audit import ParamAudit

    body = client.post(
        "/api/v1/pipeline/draft/merge-param", json={"profile": "prod"}, headers=_auth(client)
    ).json()["data"]
    assert body["merged"] is False
    assert body["reason"] == "no_param_draft"
    assert body["auditId"] is None
    assert db_session.query(ParamAudit).filter(ParamAudit.action == "draft.merge_param").count() == 0


def test_merge_param_requires_auth(client):
    resp = client.post("/api/v1/pipeline/draft/merge-param", json={"profile": "prod"})
    assert resp.status_code == 401
