"""agent 模型上报端点：machine token 鉴权、幂等覆盖（TDD RED → GREEN）。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.db.database import get_db
from app.main import create_app
from app.models.model_registry import ParamModelCard
from app.models.service_registry import ParamModelDeployment, ParamServiceRegistry
from app.repositories.user_repository import UserRepository
from app.services import machine_service
from app.services.auth_service import hash_password
from app.services.machine_service import MachineCreate


def _client(db_session, monkeypatch, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    UserRepository(db_session).create("alice", hash_password("correct-horse"), "admin")
    return TestClient(app)


def _token(client, db_session):
    _, code = machine_service.create_machine(
        db_session, MachineCreate(machineId="node-a01", addr="10.0.0.9"), actor="alice"
    )
    response = client.post(
        "/api/v1/agent/register",
        json={
            "register_code": code,
            "machine": {"machine_id": "node-a01", "addr": "10.0.0.9"},
            "workloads": [],
        },
    )
    assert response.status_code == 200
    return response.json()["data"]["machine_token"]


def test_agent_model_and_deployment_reports(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    token = _token(client, db_session)
    headers = {"Authorization": f"Bearer {token}"}
    card = {
        "id": "m1", "name": "Model", "kind": "stt", "version": "2",
        "provider": "demo", "backendName": "stt.demo", "weightFormat": "safetensors",
        "defaultLoadParams": {}, "status": "available",
    }

    assert client.post("/api/v1/agent/model-cards", json={"cards": [card]}).status_code == 401
    assert client.post("/api/v1/agent/model-cards", json={"cards": [card]}, headers=headers).status_code == 200
    assert client.post("/api/v1/agent/model-cards", json={"cards": [card]}, headers=headers).status_code == 200
    rows = db_session.query(ParamModelCard).filter_by(model_id="m1").all()
    assert len(rows) == 1
    assert rows[0].version == "2"
    assert rows[0].synced_at is not None

    deployment = {
        "service_id": "svc-1", "model_card_id": "m1", "startup_params": {"chunk": 4},
        "agent_state": "online",
    }
    response = client.post(
        "/api/v1/agent/model-deployments", json={"deployments": [deployment]}, headers=headers
    )
    assert response.status_code == 200
    assert db_session.query(ParamServiceRegistry).count() == 1
    assert db_session.query(ParamModelDeployment).count() == 1
