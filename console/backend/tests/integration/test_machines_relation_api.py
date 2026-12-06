"""机器关联视图端点：列表摘要 / 详情聚合 / 404（TDD RED → GREEN）。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import console as console_settings
from app.db.database import get_db
from app.main import create_app
from app.models.bas_machine import BasMachine
from app.repositories.bas_user_repository import BasUserRepository
from app.services.auth_service import hash_password, throttle


@pytest.fixture
def client(db_session, monkeypatch, tmp_path):
    config = tmp_path / "config"
    config.mkdir()
    monkeypatch.setattr(console_settings, "param_config_dir", str(config))
    monkeypatch.setattr(
        "app.services.cfg_machine_config_service.expected_map", lambda db, profile: {}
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


def test_relation_list_returns_summary_without_snapshot_payload(client, db_session):
    db_session.add(
        BasMachine(machine_id="node-r01", addr="10.8.8.1", profile="prod", state="ok")
    )
    db_session.commit()

    response = client.get("/api/v1/machines/relation", headers=_auth(client))
    assert response.status_code == 200
    rows = response.json()["data"]
    row = next(item for item in rows if item["machineId"] == "node-r01")
    assert row["snapshot"]["state"] == "offline"
    assert row["pipelineCompare"] == "offline"
    assert "catalog" not in row["snapshot"]


def test_relation_detail_returns_all_sections(client, db_session):
    db_session.add(
        BasMachine(machine_id="node-r02", addr="10.8.8.2", profile="prod", state="ok")
    )
    db_session.commit()

    response = client.get("/api/v1/machines/node-r02/relation", headers=_auth(client))
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["machine"]["machineId"] == "node-r02"
    for key in ("instances", "pipeline", "snapshot", "models", "services", "params", "cluster"):
        assert key in data
    assert data["snapshot"]["graph"]["specHash"] == ""
    assert data["pipeline"]["publishedUnsupported"] is True


def test_relation_detail_404_for_unknown_machine(client):
    response = client.get("/api/v1/machines/no-such-node/relation", headers=_auth(client))
    assert response.status_code == 404
