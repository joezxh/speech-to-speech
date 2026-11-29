"""模型/服务注册 API：读给操作员、写仅管理员，受管字段可改（TDD RED → GREEN）。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.db.database import get_db
from app.main import create_app
from app.models.model_registry import ParamModelCard
from app.repositories.user_repository import UserRepository
from app.services import auth_service, seed_service


def _client(db_session, monkeypatch, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    UserRepository(db_session).create("alice", auth_service.hash_password("correct-horse"), "admin")
    UserRepository(db_session).create("op", auth_service.hash_password("correct-horse"), "operator")
    seed_service.apply_seeds(db_session, seed_service.DEFAULT_SEED_DIR)
    return TestClient(app)


def _headers(client, username="alice"):
    token = client.post(
        "/api/v1/auth/login", json={"username": username, "password": "correct-horse"}
    ).json()["data"]
    return {"Authorization": f"Bearer {token['accessToken']}"}


def test_models_list_and_backend_detail(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)

    assert client.get("/api/v1/models").status_code == 401
    listed = client.get("/api/v1/models", headers=_headers(client, "op")).json()["data"]
    assert listed["total"] >= 17
    assert "managedStatus" in listed["items"][0]

    backend = listed["items"][0]["backendName"]
    detail = client.get(f"/api/v1/models/backends/{backend}", headers=_headers(client)).json()["data"]
    assert detail["backendKey"] == backend
    assert detail["paramSchema"]


def test_model_managed_fields_are_admin_only(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    model_id = db_session.query(ParamModelCard).first().model_id
    body = {"managedStatus": "disabled", "managedNotes": "hold"}

    denied = client.put(f"/api/v1/models/{model_id}", json=body, headers=_headers(client, "op"))
    assert denied.status_code == 403

    updated = client.put(f"/api/v1/models/{model_id}", json=body, headers=_headers(client)).json()["data"]
    assert updated["managedStatus"] == "disabled"
    assert db_session.query(ParamModelCard).filter_by(model_id=model_id).one().managed_notes == "hold"


def test_service_crud_and_sync_endpoint(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    headers = _headers(client)

    created = client.post(
        "/api/v1/services",
        json={"serviceId": "svc-1", "machineId": "node-1", "kind": "pipeline", "engine": "qwen3", "port": 8765},
        headers=headers,
    )
    assert created.status_code == 200
    assert client.put(
        "/api/v1/services/svc-1", json={"state": "draining"}, headers=headers
    ).status_code == 200
    assert client.get("/api/v1/services/svc-1", headers=headers).json()["data"]["state"] == "draining"

    from app.routers import models as models_router

    monkeypatch.setattr(
        models_router.sync_service, "sync_all", lambda db: {"ok": True, "degraded": [], "summary": {}}
    )
    synced = client.post("/api/v1/models/sync", headers=headers)
    assert synced.status_code == 200
    assert synced.json()["data"]["ok"] is True

    assert client.delete("/api/v1/services/svc-1", headers=headers).status_code == 200
    assert client.get("/api/v1/services/svc-1", headers=headers).status_code == 404
