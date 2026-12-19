"""字典表管理 API（分页 CRUD）契约与权限集成测试（TDD）。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.db.database import get_db
from app.main import create_app
from app.repositories.bas_user_repository import BasUserRepository
from app.services.auth_service import hash_password
from app.models.metadata_dictionary import MetadataDictionary

BASE = "/api/v1/metadata-dictionary/entries"


def _auth(client, username="alice"):
    tokens = client.post(
        "/api/v1/auth/login", json={"username": username, "password": "correct-horse"}
    ).json()["data"]
    return {"Authorization": f"Bearer {tokens['accessToken']}"}


def _operator_client(db_session):
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    BasUserRepository(db_session).create("op", hash_password("correct-horse"), "operator")
    return TestClient(app)


def _seed_rows(db_session, n=5):
    rows = [
        MetadataDictionary(
            category="emotion", code=f"e{i}", locale="zh-CN",
            label=f"情感{i}", sort_order=i, enabled=True,
        )
        for i in range(n)
    ]
    db_session.add_all(rows)
    db_session.commit()
    return rows


def test_entries_paginated(client, db_session):
    _seed_rows(db_session, 5)
    body = client.get(f"{BASE}?category=emotion&page=2&page_size=2", headers=_auth(client)).json()
    assert body["code"] == 200
    data = body["data"]
    assert data["total"] == 5
    assert data["page"] == 2
    assert data["pageSize"] == 2
    assert len(data["list"]) == 2
    assert set(data["list"][0]) >= {"id", "category", "code", "locale", "modelId", "label", "sortOrder", "enabled"}


def test_entries_filter_by_category_and_locale(client, db_session):
    db_session.add_all([
        MetadataDictionary(category="emotion", code="happy", locale="zh-CN", label="开心", sort_order=1, enabled=True),
        MetadataDictionary(category="emotion", code="happy", locale="en-US", label="Happy", sort_order=1, enabled=True),
        MetadataDictionary(category="language", code="zh-CN", locale="zh-CN", label="中文", sort_order=1, enabled=True),
    ])
    db_session.commit()
    data = client.get(f"{BASE}?category=emotion&locale=zh-CN", headers=_auth(client)).json()["data"]
    assert data["total"] == 1
    assert data["list"][0]["label"] == "开心"


def test_entries_search_by_q(client, db_session):
    db_session.add_all([
        MetadataDictionary(category="emotion", code="happy", locale="zh-CN", label="开心", sort_order=1, enabled=True),
        MetadataDictionary(category="emotion", code="sad", locale="zh-CN", label="悲伤", sort_order=2, enabled=True),
    ])
    db_session.commit()
    data = client.get(f"{BASE}?q=开心", headers=_auth(client)).json()["data"]
    assert data["total"] == 1
    assert data["list"][0]["code"] == "happy"


def test_create_entry(client, db_session):
    payload = {"category": "speed", "code": "1.5", "locale": "zh-CN", "label": "1.5倍", "sortOrder": 15, "enabled": True}
    resp = client.post(BASE, json=payload, headers=_auth(client))
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["code"] == "1.5"
    assert data["label"] == "1.5倍"
    assert db_session.query(MetadataDictionary).count() == 1


def test_create_duplicate_conflict(client, db_session):
    payload = {"category": "speed", "code": "1.5", "locale": "zh-CN", "label": "1.5倍", "sortOrder": 15, "enabled": True}
    assert client.post(BASE, json=payload, headers=_auth(client)).status_code == 200
    resp = client.post(BASE, json=payload, headers=_auth(client))
    assert resp.status_code == 409
    assert resp.json()["code"] == "conflict"


def test_update_entry(client, db_session):
    rows = _seed_rows(db_session, 1)
    row_id = rows[0].id
    resp = client.put(f"{BASE}/{row_id}", json={"label": "新标签", "sortOrder": 99, "enabled": False}, headers=_auth(client))
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["label"] == "新标签"
    assert data["sortOrder"] == 99
    assert data["enabled"] is False


def test_delete_entry_soft_deletes(client, db_session):
    rows = _seed_rows(db_session, 1)
    row_id = rows[0].id
    resp = client.delete(f"{BASE}/{row_id}", headers=_auth(client))
    assert resp.status_code == 200
    assert db_session.get(MetadataDictionary, row_id).is_deleted is True
    data = client.get(f"{BASE}?category=emotion", headers=_auth(client)).json()["data"]
    assert data["total"] == 0


def test_create_and_filter_by_model(client, db_session):
    common = {"category": "emotion", "code": "happy", "locale": "zh-CN", "label": "开心"}
    assert client.post(BASE, json={**common, "modelId": ""}, headers=_auth(client)).status_code == 200
    assert client.post(BASE, json={**common, "modelId": "tts-a", "label": "开心A"}, headers=_auth(client)).status_code == 200
    # 同 code/locale 不同 model 不冲突；同 model 再建才 409。
    assert client.post(BASE, json={**common, "modelId": "tts-a", "label": "重复"}, headers=_auth(client)).status_code == 409

    all_rows = client.get(f"{BASE}?q=happy", headers=_auth(client)).json()["data"]
    assert all_rows["total"] == 2
    assert {row["modelId"] for row in all_rows["list"]} == {"", "tts-a"}

    scoped = client.get(f"{BASE}?model_id=tts-a", headers=_auth(client)).json()["data"]
    assert scoped["total"] == 1
    assert scoped["list"][0]["label"] == "开心A"

    glob = client.get(f"{BASE}?model_id=", headers=_auth(client)).json()["data"]
    assert glob["total"] == 1
    assert glob["list"][0]["modelId"] == ""


def test_update_model_id(client, db_session):
    row = _seed_rows(db_session, 1)[0]
    resp = client.put(f"{BASE}/{row.id}", json={"modelId": "tts-a"}, headers=_auth(client))
    assert resp.status_code == 200
    assert resp.json()["data"]["modelId"] == "tts-a"
    assert db_session.get(MetadataDictionary, row.id).model_id == "tts-a"


def test_operator_can_read_but_not_write(client, db_session):
    _seed_rows(db_session, 1)
    op = _operator_client(db_session)
    assert op.get(f"{BASE}?category=emotion", headers=_auth(op, "op")).status_code == 200
    resp = op.post(BASE, json={"category": "speed", "code": "2", "locale": "zh-CN", "label": "2x"}, headers=_auth(op, "op"))
    assert resp.status_code == 403
