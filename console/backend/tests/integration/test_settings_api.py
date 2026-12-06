"""前台设置 HTTP 契约（spec 2026-11-28 §后端 3）。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.db.database import get_db
from app.main import create_app
from app.models.cfg_front_setting import CfgFrontSetting
from app.models.ops_audit import OpsAudit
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


def _auth(client: TestClient, username: str = "alice") -> dict:
    tokens = client.post(
        "/api/v1/auth/login", json={"username": username, "password": "correct-horse"}
    ).json()["data"]
    return {"Authorization": f"Bearer {tokens['accessToken']}"}


@pytest.fixture(autouse=True)
def fake_hot_update(monkeypatch):
    """设置页保存走真实下发链路；测试用假 ack 隔离 agent，记录 patch 供断言。"""
    calls: list[dict] = []

    def fake(db, profile, *, scope, target, session, actor, role, request_id=""):
        calls.append({"scope": scope, "target": target, "session": session})
        return {
            "updated": [], "failed": [], "perMachine": [],
            "auditId": "fake-audit", "hint": "",
        }

    monkeypatch.setattr("app.services.hot_update_service.update", fake)
    return calls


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


def test_put_stores_values_and_dispatches_a_real_patch(client, auth, db_session, fake_hot_update):
    resp = client.put(
        "/api/v1/settings/front",
        headers=auth,
        json={"values": {"thresh": 0.8, "init_chat_prompt": "你是客服助手"}},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["values"]["thresh"] == 0.8
    assert data["applied"] == ["init_chat_prompt", "thresh"]
    assert data["notApplied"] == []
    assert data["hotUpdateError"] is None
    assert fake_hot_update == [{
        "scope": "all", "target": None,
        "session": {
            "audio": {"input": {"turn_detection": {"threshold": 0.8}}},
            "instructions": "你是客服助手",
        },
    }]
    assert data["updatedAt"] is not None
    rows = db_session.query(CfgFrontSetting).all()
    assert {row.config_key for row in rows} == {"thresh", "init_chat_prompt"}
    audit = db_session.query(OpsAudit).filter(OpsAudit.action == "settings.front.update").one()
    assert sorted(audit.fields) == ["init_chat_prompt", "thresh"]


def test_voice_is_stored_but_reported_as_not_applied(client, auth, fake_hot_update):
    resp = client.put(
        "/api/v1/settings/front", headers=auth, json={"values": {"voice": "aiden"}}
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["values"]["voice"] == "aiden"
    assert data["applied"] == []
    assert data["notApplied"] == ["voice"]
    assert "重启" in data["hotUpdateHint"]
    assert fake_hot_update == []  # 白名单外字段绝不进入 patch


def test_hot_update_failure_keeps_the_stored_value_but_not_applied(client, auth, db_session, monkeypatch):
    from app.core.errors import ApiError

    def fail(*args, **kwargs):
        raise ApiError("agent_unreachable", "no agent acknowledged the update", 502)

    monkeypatch.setattr("app.services.hot_update_service.update", fail)
    resp = client.put(
        "/api/v1/settings/front", headers=auth, json={"values": {"thresh": 0.7}}
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["values"]["thresh"] == 0.7
    assert data["applied"] == []
    assert "agent_unreachable" in data["hotUpdateError"]
    assert db_session.query(CfgFrontSetting).filter_by(config_key="thresh").one().value == "0.7"


def test_patch_owner_wins_when_two_aliases_share_a_path(client, auth, fake_hot_update):
    client.put(
        "/api/v1/settings/front",
        headers=auth,
        json={"values": {"init_chat_prompt": "owner", "instructions": "alias"}},
    )
    assert fake_hot_update[-1]["session"]["instructions"] == "owner"


def test_put_rejects_the_whole_batch_on_a_bad_value(client, auth, db_session):
    resp = client.put(
        "/api/v1/settings/front",
        headers=auth,
        json={"values": {"thresh": "not-a-number"}},
    )
    assert resp.status_code == 400
    assert db_session.query(CfgFrontSetting).count() == 0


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
    assert db_session.query(CfgFrontSetting).count() == 0


def test_reset_clears_every_row(client, auth, db_session):
    client.put("/api/v1/settings/front", headers=auth, json={"values": {"thresh": 0.9}})
    resp = client.post("/api/v1/settings/front/reset", headers=auth)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["values"]["thresh"] == 0.6
    assert data["updatedAt"] is None
    assert db_session.query(CfgFrontSetting).count() == 0


def test_operator_may_read_and_write(client, operator_auth):
    assert client.get("/api/v1/settings/front", headers=operator_auth).status_code == 200
    assert client.put(
        "/api/v1/settings/front", headers=operator_auth, json={"values": {"thresh": 0.7}}
    ).status_code == 200


def test_anonymous_is_rejected(client):
    assert client.get("/api/v1/settings/front").status_code == 401
