"""Provider API 集成测试（完整 HTTP 生命周期）。"""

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


def test_list_providers_seeded_with_self(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    data = client.get("/api/v1/providers", headers=_headers(client, "op")).json()["data"]
    assert data["total"] >= 1
    items = data["items"]
    self_p = next((p for p in items if p["providerId"] == "self"), None)
    assert self_p is not None
    assert self_p["type"] == "self"
    assert self_p["name"] == "Local Self-Hosted"
    assert self_p["apikey"] is None


def test_create_openai_provider(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    body = {
        "providerId": "openai",
        "name": "OpenAI",
        "type": "openai",
        "apikey": "sk-real-key-1234567890abcdef",
        "baseurl": "https://api.openai.com/v1",
        "timeoutSec": 30.0,
        "retryPolicy": {"max_retries": 3},
        "notes": "Primary LLM",
    }
    created = client.post("/api/v1/providers", json=body, headers=_headers(client)).json()["data"]
    assert created["providerId"] == "openai"
    assert created["apikey"] == "sk-real-key-1234567890abcdef"


def test_create_provider_unauthorized(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    body = {"providerId": "test", "type": "custom"}
    denied_op = client.post("/api/v1/providers", json=body, headers=_headers(client, "op"))
    assert denied_op.status_code == 403


def test_create_duplicate_provider_returns_409(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    body = {"providerId": "openai", "type": "openai"}
    client.post("/api/v1/providers", json=body, headers=_headers(client))
    dup = client.post("/api/v1/providers", json=body, headers=_headers(client))
    assert dup.status_code == 409


def test_get_provider_shows_raw_apikey(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    client.post(
        "/api/v1/providers",
        json={"providerId": "openai", "type": "openai", "apikey": "sk-long-key"},
        headers=_headers(client),
    )
    detail = client.get("/api/v1/providers/openai", headers=_headers(client)).json()["data"]
    assert detail["apikey"] == "sk-long-key"


def test_list_providers_masks_apikey(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    client.post(
        "/api/v1/providers",
        json={"providerId": "openai", "type": "openai", "apikey": "sk-long-key-value-1234"},
        headers=_headers(client),
    )
    items = client.get("/api/v1/providers", headers=_headers(client, "op")).json()["data"]["items"]
    openai = next(p for p in items if p["providerId"] == "openai")
    assert openai["apikey"] != "sk-long-key-value-1234"
    assert "****" in openai["apikey"]


def test_update_provider(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    client.post(
        "/api/v1/providers",
        json={"providerId": "openai", "type": "openai", "name": "OpenAI v1", "apikey": "old"},
        headers=_headers(client),
    )
    updated = client.put(
        "/api/v1/providers/openai",
        json={"name": "OpenAI v2", "apikey": "new-key"},
        headers=_headers(client),
    ).json()["data"]
    assert updated["name"] == "OpenAI v2"
    assert updated["apikey"] == "new-key"


def test_update_nonexistent_provider_returns_404(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    resp = client.put(
        "/api/v1/providers/nope", json={"name": "x"}, headers=_headers(client)
    )
    assert resp.status_code == 404


def test_delete_provider(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    client.post(
        "/api/v1/providers",
        json={"providerId": "openai", "type": "openai"},
        headers=_headers(client),
    )
    deleted = client.delete("/api/v1/providers/openai", headers=_headers(client)).json()["data"]
    assert deleted["deleted"] is True

    resp = client.get("/api/v1/providers/openai", headers=_headers(client))
    assert resp.status_code == 404


def test_delete_self_provider_forbidden(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    resp = client.delete("/api/v1/providers/self", headers=_headers(client))
    assert resp.status_code == 403


def test_models_list_provider_filter(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    client.post(
        "/api/v1/providers",
        json={"providerId": "openai", "type": "openai", "name": "OpenAI"},
        headers=_headers(client),
    )
    db_session.expire_all()

    # seed 后所有卡片都是 self provider
    resp = client.get("/api/v1/models?provider_id=self", headers=_headers(client))
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total"] >= 1
    assert all(item.get("providerId") == "self" for item in data["items"])

    resp2 = client.get("/api/v1/models?provider_id=openai", headers=_headers(client))
    assert resp2.status_code == 200
    assert resp2.json()["data"]["total"] == 0


def test_model_card_includes_provider_details(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    data = client.get("/api/v1/models", headers=_headers(client, "op")).json()["data"]
    card = data["items"][0]
    assert "providerId" in card
    assert "providerName" in card
    assert "providerType" in card
    assert card["providerId"] == "self"
    assert card["providerName"] == "Local Self-Hosted"
    assert card["providerType"] == "self"