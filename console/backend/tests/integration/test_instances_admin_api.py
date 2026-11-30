from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import console as console_settings
from app.db.database import get_db
from app.main import create_app
from app.models.bas_instance import BasInstance
from app.repositories.ops_audit_repository import OpsAuditRepository
from app.repositories.bas_instance_repository import BasInstanceRepository
from app.repositories.bas_user_repository import BasUserRepository
from app.services import ops_instance_monitor
from app.services.auth_service import hash_password


@pytest.fixture
def client(db_session, monkeypatch, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))
    monkeypatch.setattr(console_settings, "param_catalog_path", str(tmp_path / "missing.yaml"))
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    BasUserRepository(db_session).create("op", hash_password("correct-horse"), "operator")
    BasUserRepository(db_session).create("ad", hash_password("correct-horse"), "admin")
    db_session.add(
        BasInstance(
            instance_id="pipe-a",
            base_url="http://a:8765",
            weight=1,
            labels_json={},
            enabled=True,
            drain_requested=False,
        )
    )
    db_session.commit()
    ops_instance_monitor.reset_for_tests()
    ops_instance_monitor.refresh_specs(db_session)
    yield TestClient(app)
    ops_instance_monitor.reset_for_tests()


def _auth(client, user="op"):
    tokens = client.post("/api/v1/auth/login", json={"username": user, "password": "correct-horse"}).json()["data"]
    return {"Authorization": f"Bearer {tokens['accessToken']}"}


def test_drain_persists_flags_and_audits(client, db_session):
    response = client.post("/api/v1/instances/pipe-a/drain", headers=_auth(client))
    assert response.status_code == 200
    assert response.json()["data"]["drain_requested"] is True
    assert BasInstanceRepository(db_session).get_by_instance_id("pipe-a").drain_requested is True
    assert ops_instance_monitor.registry.get("pipe-a").status == "draining"
    rows, _ = OpsAuditRepository(db_session).list(action="instance.drain", profile="pipe-a")
    assert len(rows) == 1 and rows[0].actor == "op" and rows[0].fields == ["drain_requested"]


def test_undrain_restores_allocatability(client):
    client.post("/api/v1/instances/pipe-a/drain", headers=_auth(client))
    client.post("/api/v1/instances/pipe-a/undrain", headers=_auth(client))
    # 从未探测过 → 回 unknown，等首轮巡检（spec §6.2）
    assert ops_instance_monitor.registry.get("pipe-a").status == "unknown"


def test_unknown_instance_is_404(client):
    assert client.post("/api/v1/instances/nope/drain", headers=_auth(client)).status_code == 404


def test_bad_window_is_400(client):
    body = client.get("/api/v1/instances/pipe-a/metrics?window=30m", headers=_auth(client)).json()
    assert body["code"] != 200


def test_detail_route_returns_probe_history(client, db_session):
    from app.services.pool import PoolState

    ops_instance_monitor.registry.observe_success("pipe-a", PoolState(reachable=True, size=2, units=()), 8)
    data = client.get("/api/v1/instances/pipe-a", headers=_auth(client)).json()["data"]
    assert data["instance_id"] == "pipe-a" and data["probeHistory"][-1] == 8
