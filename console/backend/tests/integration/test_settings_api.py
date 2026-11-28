"""前台设置 HTTP 契约（spec 2026-11-28 §后端 3）。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.db.database import get_db
from app.main import create_app
from app.models.front_setting import ParamFrontSetting
from app.models.param_audit import ParamAudit
from app.repositories.user_repository import UserRepository
from app.services.auth_service import hash_password


@pytest.fixture
def client(db_session, monkeypatch, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))

    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    UserRepository(db_session).create("alice", hash_password("correct-horse"), "admin")
    UserRepository(db_session).create("op", hash_password("correct-horse"), "operator")
    yield TestClient(app)


def _auth(client: TestClient, username: str = "alice") -> dict:
    tokens = client.post(
        "/api/v1/auth/login", json={"username": username, "password": "correct-horse"}
    ).json()["data"]
    return {"Authorization": f"Bearer {tokens['accessToken']}"}


@pytest.fixture
def auth(client):
    return _auth(client)


@pytest.fixture
def operator_auth(client):
    return _auth(client, "op")


def test_get_front_returns_the_seven_fields_and_defaults(client, auth):
    resp = client.get("/api/v1/settings/front", headers=auth)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert [f["key"] for f in data["fields"]] == [
        "thresh", "min_silence_ms", "qwen3_asr_language",
        "init_chat_prompt", "instructions", "qwen3_tts_speaker", "voice",
    ]
    assert data["defaults"]["thresh"] == 0.6
    assert data["values"]["thresh"] == 0.6
    assert data["updatedAt"] is None


def test_put_stores_values_and_audits_only_keys(client, auth, db_session):
    resp = client.put(
        "/api/v1/settings/front",
        headers=auth,
        json={"values": {"thresh": 0.8, "init_chat_prompt": "你是客服助手"}},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["values"]["thresh"] == 0.8
    assert data["applied"] == ["init_chat_prompt", "thresh"]
    assert data["updatedAt"] is not None
    rows = db_session.query(ParamFrontSetting).all()
    assert {row.config_key for row in rows} == {"thresh", "init_chat_prompt"}
    audit = db_session.query(ParamAudit).filter(ParamAudit.action == "settings.front.update").one()
    assert sorted(audit.fields) == ["init_chat_prompt", "thresh"]


def test_put_rejects_the_whole_batch_on_a_bad_value(client, auth, db_session):
    resp = client.put(
        "/api/v1/settings/front",
        headers=auth,
        json={"values": {"thresh": "not-a-number"}},
    )
    assert resp.status_code == 400
    assert db_session.query(ParamFrontSetting).count() == 0


def test_put_rejects_unknown_keys(client, auth):
    resp = client.put("/api/v1/settings/front", headers=auth, json={"values": {"nope": 1}})
    assert resp.status_code == 400


def test_put_rejects_a_prompt_over_two_thousand_characters(client, auth):
    resp = client.put(
        "/api/v1/settings/front",
        headers=auth,
        json={"values": {"init_chat_prompt": "x" * 2001}},
    )
    assert resp.status_code == 400


def test_put_rejects_a_value_out_of_range(client, auth):
    resp = client.put(
        "/api/v1/settings/front",
        headers=auth,
        json={"values": {"thresh": 5}},
    )
    assert resp.status_code == 400


def test_put_rejects_a_value_outside_the_enum(client, auth):
    resp = client.put(
        "/api/v1/settings/front", headers=auth, json={"values": {"qwen3_asr_language": "fr"}}
    )
    assert resp.status_code == 400


def test_null_value_drops_the_row_and_falls_back_to_the_default(client, auth, db_session):
    client.put("/api/v1/settings/front", headers=auth, json={"values": {"thresh": 0.9}})
    resp = client.put("/api/v1/settings/front", headers=auth, json={"values": {"thresh": None}})
    assert resp.status_code == 200
    assert resp.json()["data"]["values"]["thresh"] == 0.6
    assert db_session.query(ParamFrontSetting).count() == 0


def test_reset_clears_every_row(client, auth, db_session):
    client.put("/api/v1/settings/front", headers=auth, json={"values": {"thresh": 0.9}})
    resp = client.post("/api/v1/settings/front/reset", headers=auth)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["values"]["thresh"] == 0.6
    assert data["updatedAt"] is None
    assert db_session.query(ParamFrontSetting).count() == 0


def test_operator_may_read_and_write(client, operator_auth):
    assert client.get("/api/v1/settings/front", headers=operator_auth).status_code == 200
    assert client.put(
        "/api/v1/settings/front", headers=operator_auth, json={"values": {"thresh": 0.7}}
    ).status_code == 200


def test_anonymous_is_rejected(client):
    assert client.get("/api/v1/settings/front").status_code == 401
