"""后端管理 API 集成测试：CRUD + D1 source 权限矩阵 + 卡片只读字段回归。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.db.database import get_db
from app.main import create_app
from app.repositories.bas_user_repository import BasUserRepository
from app.services import auth_service, seed_service


def _client(db_session, monkeypatch, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    BasUserRepository(db_session).create("alice", auth_service.hash_password("correct-horse"), "admin")
    BasUserRepository(db_session).create("op", auth_service.hash_password("correct-horse"), "operator")
    seed_service.apply_seeds(db_session, seed_service.DEFAULT_SEED_DIR)
    return TestClient(app)


def _headers(client, username="alice"):
    token = client.post(
        "/api/v1/auth/login", json={"username": username, "password": "correct-horse"}
    ).json()["data"]
    return {"Authorization": f"Bearer {token['accessToken']}"}


def test_list_backends_contains_seeded_transformers_with_schema(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    data = client.get("/api/v1/backends", headers=_headers(client, "op")).json()["data"]
    assert data["total"] >= 41
    row = next((b for b in data["items"] if b["backendKey"] == "llm.transformers"), None)
    assert row is not None
    assert row["source"] == "builtin_seed"
    assert row["status"] == "implemented"
    assert row["paramSchema"]


def test_create_backend_is_user_owned(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    resp = client.post(
        "/api/v1/backends",
        json={"backendName": "my-llm", "kind": "llm", "displayName": "自建后端", "paramSchema": {"k": {"type": "string"}}},
        headers=_headers(client),
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["backendKey"] == "llm.my-llm"
    assert data["source"] == "user"


def test_create_duplicate_backend_returns_409(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    body = {"backendName": "stt.dup", "kind": "stt"}
    assert client.post("/api/v1/backends", json=body, headers=_headers(client)).status_code == 200
    dup = client.post("/api/v1/backends", json=body, headers=_headers(client))
    assert dup.status_code == 409


def test_operator_cannot_create_backend(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    resp = client.post("/api/v1/backends", json={"backendName": "stt.x", "kind": "stt"}, headers=_headers(client, "op"))
    assert resp.status_code == 403


def test_update_seed_notes_only_is_allowed(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    resp = client.put(
        "/api/v1/backends/llm.transformers", json={"notes": "内部备注"}, headers=_headers(client)
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["notes"] == "内部备注"


def test_update_seed_sync_field_is_forbidden(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    resp = client.put(
        "/api/v1/backends/llm.transformers", json={"kind": "stt"}, headers=_headers(client)
    )
    assert resp.status_code == 403


def test_update_user_backend_sync_field_is_allowed(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    client.post("/api/v1/backends", json={"backendName": "stt.user", "kind": "stt"}, headers=_headers(client))
    resp = client.put("/api/v1/backends/stt.user", json={"vramMb": 512}, headers=_headers(client))
    assert resp.status_code == 200
    assert resp.json()["data"]["vramMb"] == 512


def test_delete_backend_referenced_by_card_is_forbidden(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    card = client.post(
        "/api/v1/models",
        json={"modelId": "ref-card", "name": "Ref", "kind": "llm", "backendName": "llm.transformers"},
        headers=_headers(client),
    )
    assert card.status_code == 200
    resp = client.delete("/api/v1/backends/llm.transformers", headers=_headers(client))
    assert resp.status_code == 403


def test_delete_unreferenced_backend_succeeds(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    client.post("/api/v1/backends", json={"backendName": "stt.free", "kind": "stt"}, headers=_headers(client))
    resp = client.delete("/api/v1/backends/stt.free", headers=_headers(client))
    assert resp.status_code == 200
    assert resp.json()["data"]["deleted"] is True


def test_update_card_with_backend_name_keeps_reported_field(db_session, monkeypatch, tmp_path):
    """回归：卡片 backendName 由 pipeline/agent 上报，PUT /models 不得改动它。"""
    client = _client(db_session, monkeypatch, tmp_path)
    created = client.post(
        "/api/v1/models",
        json={"modelId": "ro-card", "name": "RO", "kind": "llm", "backendName": "llm.transformers"},
        headers=_headers(client),
    ).json()["data"]
    assert created["backendName"] == "llm.transformers"
    resp = client.put("/api/v1/models/ro-card", json={"backendName": "llm.other"}, headers=_headers(client))
    assert resp.status_code == 200
    assert resp.json()["data"]["backendName"] == "llm.transformers"
