from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import console as console_settings
from app.db.database import get_db
from app.main import create_app
from app.repositories.ops_audit_repository import OpsAuditRepository
from app.repositories.bas_user_repository import BasUserRepository
from app.services.auth_service import hash_password


@pytest.fixture
def client(db_session, monkeypatch, tmp_path):
    config = tmp_path / "config"
    config.mkdir()
    (config / "prod.yaml").write_text("schema_version: 1\n", encoding="utf-8")
    monkeypatch.setattr(console_settings, "param_config_dir", str(config))

    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))

    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    BasUserRepository(db_session).create("alice", hash_password("correct-horse"), "admin")
    return TestClient(app)


def _auth(client):
    tokens = client.post(
        "/api/v1/auth/login", json={"username": "alice", "password": "correct-horse"}
    ).json()["data"]
    return {"Authorization": f"Bearer {tokens['accessToken']}"}


def test_audit_records_field_names_but_never_values(client, db_session):
    OpsAuditRepository(db_session).record(
        actor="alice", role="admin", action="draft.patch", profile="prod",
        fields=["vad.min_silence_ms", "llm.api_key"], duration_s=41.2, request_id="req-1",
    )
    entry = client.get("/api/v1/profiles/prod/audit", headers=_auth(client)).json()["data"]["list"][0]
    assert entry["fields"] == ["vad.min_silence_ms", "llm.api_key"]
    assert entry["role"] == "admin" and entry["requestId"] == "req-1"
    assert "values" not in entry and "detail" not in entry
    assert "version" not in entry


def test_audit_field_filter_narrows_the_result(client, db_session):
    repo = OpsAuditRepository(db_session)
    repo.record(actor="alice", role="admin", action="draft.patch", profile="prod", fields=["vad.min_silence_ms"])
    repo.record(actor="alice", role="admin", action="draft.patch", profile="prod", fields=["stt.language"])
    data = client.get(
        "/api/v1/profiles/prod/audit?field=vad.min_silence_ms", headers=_auth(client)
    ).json()["data"]
    assert data["total"] == 1
    assert data["list"][0]["fields"] == ["vad.min_silence_ms"]
