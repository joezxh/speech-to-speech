"""agent 内省通道端到端：机器令牌上报快照 → 摘要不一致触发采集命令。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.db.database import get_db
from app.main import create_app
from app.models.bas_instance import BasInstance
from app.models.pipe_engine_snapshot import PipeEngineSnapshot
from app.repositories.bas_user_repository import BasUserRepository
from app.services import bas_machine_service
from app.services.auth_service import hash_password
from app.services.bas_machine_service import BasMachineCreate


def _client(db_session, monkeypatch, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    BasUserRepository(db_session).create("alice", hash_password("correct-horse"), "admin")
    return TestClient(app)


def _machine_token(client, db_session):
    _, code = bas_machine_service.create_bas_machine(
        db_session, BasMachineCreate(machineId="node-a01", addr="10.0.0.9"), actor="alice"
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


def test_pipeline_report_and_heartbeat_trigger(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    token = _machine_token(client, db_session)
    db_session.add(
        BasInstance(instance_id="inst-01", base_url="http://10.0.0.9:8000", machine_id="node-a01")
    )
    db_session.commit()
    headers = {"Authorization": f"Bearer {token}"}

    rejected = client.post(
        "/api/v1/agent/pipeline/report", json={"kind": "catalog", "payload": {}}, headers={}
    )
    assert rejected.status_code == 401

    reported = client.post(
        "/api/v1/agent/pipeline/report",
        json={
            "kind": "catalog",
            "pipeline_digest": "digest-1",
            "pipeline_version": "v1",
            "generated_at": "t1",
            "payload": {"generatedAt": "t1", "pipelineVersion": "v1", "cards": []},
        },
        headers=headers,
    )
    assert reported.status_code == 200
    row = db_session.query(PipeEngineSnapshot).one()
    assert row.digest == "digest-1"
    assert row.pipeline_version == "v1"

    heartbeat = client.post(
        "/api/v1/agent/heartbeat",
        json={
            "machine": {"machine_id": "node-a01", "addr": "10.0.0.9"},
            "capabilities": ["pipeline_inspect"],
            "workloads": [],
            "pipeline_digest": "digest-2",
        },
        headers=headers,
    )
    assert heartbeat.status_code == 200
    pulled = client.get("/api/v1/agent/commands", headers=headers)
    assert pulled.status_code == 200
    assert [item["kind"] for item in pulled.json()["data"]] == ["pipeline_inspect"]
