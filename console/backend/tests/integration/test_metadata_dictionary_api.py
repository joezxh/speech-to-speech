"""字典表只读 API 契约与权限集成测试（TDD）。"""

from __future__ import annotations

from app.models.metadata_dictionary import MetadataDictionary


def _auth(client):
    tokens = client.post(
        "/api/v1/auth/login", json={"username": "alice", "password": "correct-horse"}
    ).json()["data"]
    return {"Authorization": f"Bearer {tokens['accessToken']}"}


def _seed_rows(db_session):
    db_session.add_all(
        [
            MetadataDictionary(category="emotion", code="happy", locale="zh-CN", label="开心", sort_order=20, enabled=True),
            MetadataDictionary(category="emotion", code="happy", locale="en-US", label="Happy", sort_order=20, enabled=True),
            MetadataDictionary(category="emotion", code="neutral", locale="zh-CN", label="中性", sort_order=10, enabled=True),
            MetadataDictionary(category="emotion", code="neutral", locale="en-US", label="Neutral", sort_order=10, enabled=True),
            MetadataDictionary(category="language", code="zh-CN", locale="zh-CN", label="中文", sort_order=10, enabled=True),
            MetadataDictionary(category="language", code="zh-CN", locale="en-US", label="Chinese", sort_order=10, enabled=True),
            MetadataDictionary(category="emotion", code="sad", locale="zh-CN", label="悲伤", sort_order=30, enabled=False),
        ]
    )
    db_session.commit()


def test_dictionary_needs_a_token(client):
    assert client.get("/api/v1/metadata-dictionary").status_code == 401


def test_dictionary_groups_by_category_and_picks_locale(client, db_session):
    _seed_rows(db_session)
    body = client.get(
        "/api/v1/metadata-dictionary?locale=zh-CN", headers=_auth(client)
    ).json()
    assert body["code"] == 200
    data = body["data"]
    assert data["locale"] == "zh-CN"
    assert set(data["groups"]) == {"emotion", "language"}
    assert data["groups"]["emotion"] == [
        {"code": "neutral", "label": "中性", "sortOrder": 10},
        {"code": "happy", "label": "开心", "sortOrder": 20},
    ]


def test_dictionary_en_locale_uses_english_labels(client, db_session):
    _seed_rows(db_session)
    data = client.get(
        "/api/v1/metadata-dictionary?category=emotion&locale=en-US", headers=_auth(client)
    ).json()["data"]
    assert set(data["groups"]) == {"emotion"}
    assert data["groups"]["emotion"][0]["label"] == "Neutral"


def test_dictionary_skips_disabled_rows(client, db_session):
    _seed_rows(db_session)
    data = client.get(
        "/api/v1/metadata-dictionary?category=emotion&locale=zh-CN", headers=_auth(client)
    ).json()["data"]
    codes = [o["code"] for o in data["groups"]["emotion"]]
    assert "sad" not in codes


def test_dictionary_prefers_model_specific_label(client, db_session):
    _seed_rows(db_session)
    specific = MetadataDictionary(
        category="emotion", code="happy", locale="zh-CN", model_id="tts-a",
        label="开心（A）", sort_order=20, enabled=True,
    )
    db_session.add(specific)
    db_session.commit()

    glob = client.get(
        "/api/v1/metadata-dictionary?category=emotion&locale=zh-CN", headers=_auth(client)
    ).json()["data"]
    assert next(o for o in glob["groups"]["emotion"] if o["code"] == "happy")["label"] == "开心"

    scoped = client.get(
        "/api/v1/metadata-dictionary?category=emotion&locale=zh-CN&model_id=tts-a",
        headers=_auth(client),
    ).json()["data"]
    assert next(o for o in scoped["groups"]["emotion"] if o["code"] == "happy")["label"] == "开心（A）"

    unknown = client.get(
        "/api/v1/metadata-dictionary?category=emotion&locale=zh-CN&model_id=tts-b",
        headers=_auth(client),
    ).json()["data"]
    assert next(o for o in unknown["groups"]["emotion"] if o["code"] == "happy")["label"] == "开心"


def test_dictionary_unknown_category_returns_400(client, db_session):
    _seed_rows(db_session)
    response = client.get(
        "/api/v1/metadata-dictionary?category=unknown", headers=_auth(client)
    )
    assert response.status_code == 400
    assert response.json()["code"] == "invalid_parameter"
