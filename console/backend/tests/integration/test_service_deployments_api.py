"""服务注册页部署快照接口（2026-11-30 原型对齐）端到端。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.db.database import get_db
from app.main import create_app
from app.repositories.bas_user_repository import BasUserRepository
from app.services.auth_service import hash_password


@pytest.fixture
def client(db_session, monkeypatch, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    BasUserRepository(db_session).create("alice", hash_password("correct-horse"), "admin")
    BasUserRepository(db_session).create("op", hash_password("correct-horse"), "operator")
    yield TestClient(app)


def _auth(client, username="alice"):
    tokens = client.post(
        "/api/v1/auth/login", json={"username": username, "password": "correct-horse"}
    ).json()["data"]
    return {"Authorization": f"Bearer {tokens['accessToken']}"}


def test_deployments_route_is_not_shadowed_by_service_id(client, db_session):
    r = client.get("/api/v1/services/deployments", headers=_auth(client))
    assert r.status_code == 200
    assert r.json()["data"] == {"items": [], "checks": {}, "lastCollectAt": None}


def test_operator_can_read_deployments(client, db_session):
    assert client.get("/api/v1/services/deployments", headers=_auth(client, "op")).status_code == 200
