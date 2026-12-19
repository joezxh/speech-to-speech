"""模型/服务注册 API：读给操作员、写仅管理员，受管字段可改（TDD RED → GREEN）。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.db.database import get_db
from app.main import create_app
from app.models.mdl_registry import MdlCard
from app.repositories.bas_user_repository import BasUserRepository
from app.services import auth_service, seed_service


def _client(db_session, monkeypatch, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    BasUserRepository(db_session).create("alice", auth_service.hash_password("correct-horse"), "admin")
    BasUserRepository(db_session).create("op", auth_service.hash_password("correct-horse"), "operator")
    seed_service.apply_seeds(db_session, seed_service.DEFAULT_SEED_DIR)
    return TestClient(app)


def _headers(client, username="alice"):
    token = client.post(
        "/api/v1/auth/login", json={"username": username, "password": "correct-horse"}
    ).json()["data"]
    return {"Authorization": f"Bearer {token['accessToken']}"}


def test_models_list_and_backend_detail(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)

    assert client.get("/api/v1/models").status_code == 401
    listed = client.get("/api/v1/models", headers=_headers(client, "op")).json()["data"]
    assert listed["total"] >= 17
    assert "managedStatus" in listed["items"][0]

    backend = listed["items"][0]["backendName"]
    detail = client.get(f"/api/v1/models/backends/{backend}", headers=_headers(client)).json()["data"]
    assert detail["backendKey"] == backend
    assert detail["paramSchema"]


def test_model_managed_fields_are_admin_only(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    model_id = db_session.query(MdlCard).first().model_id
    body = {"managedStatus": "disabled", "managedNotes": "hold"}

    denied = client.put(f"/api/v1/models/{model_id}", json=body, headers=_headers(client, "op"))
    assert denied.status_code == 403

    updated = client.put(f"/api/v1/models/{model_id}", json=body, headers=_headers(client)).json()["data"]
    assert updated["managedStatus"] == "disabled"
    assert db_session.query(MdlCard).filter_by(model_id=model_id).one().managed_notes == "hold"


def test_model_metadata_edit_persists_all_fields_without_touching_source(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    card = db_session.query(MdlCard).first()
    model_id = card.model_id
    original_source = card.source
    original_params = dict(card.default_load_params or {})
    original_tags = list(card.service_tags or [])
    original_backend = card.backend_name
    original_status = card.status

    body = {
        "name": "Renamed model", "kind": "tts", "kinds": ["vision"], "version": "9", "provider": "Vendor",
        "repoId": "vendor/repo", "backendName": "tts.vendor", "weightFormat": "gguf",
        "minVramGb": 12.5, "license": "MIT", "status": "planned",
        "notes": "edited by console", "modelNames": "m1;m2", "deployment": "cloud"
    }
    updated = client.put(f"/api/v1/models/{model_id}", json=body, headers=_headers(client)).json()["data"]
    assert updated["name"] == "Renamed model"
    assert updated["deployment"] == "cloud"
    assert updated["modelNames"] == "m1;m2"
    assert updated["minVramGb"] == 12.5
    assert updated["kinds"] == ["tts", "vision"]

    stored = db_session.query(MdlCard).filter_by(model_id=model_id).one()
    assert stored.name == "Renamed model"
    assert stored.kinds == ["tts", "vision"]
    assert stored.backend_name == original_backend
    assert stored.status == original_status
    assert stored.source == original_source
    assert stored.default_load_params == original_params
    assert stored.service_tags == original_tags
    assert stored.managed_status == card.managed_status


def test_model_file_names_alias_is_editable_and_persisted(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    model_id = db_session.query(MdlCard).first().model_id
    body = {"modelFileNames": "qwen3-asr-0.6b-hf;asr-1.7b"}

    updated = client.put(f"/api/v1/models/{model_id}", json=body, headers=_headers(client)).json()["data"]
    assert updated["modelFileNames"] == "qwen3-asr-0.6b-hf;asr-1.7b"
    listed = client.get("/api/v1/models", headers=_headers(client)).json()["data"]["items"]
    assert next(card for card in listed if card["modelId"] == model_id)["modelFileNames"] == body["modelFileNames"]
    assert db_session.query(MdlCard).filter_by(model_id=model_id).one().model_file_names == body["modelFileNames"]


def test_model_sync_accepts_machine_ids(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    captured: dict = {}

    from app.routers import mdl_models as models_router

    def fake_sync(db, **kwargs):
        captured.update(kwargs)
        return {"ok": True, "degraded": [], "summary": {}}

    monkeypatch.setattr(models_router.sync_service, "sync_all", fake_sync)
    denied = client.post(
        "/api/v1/models/sync", json={"machineIds": ["node-1"]}, headers=_headers(client, "op")
    )
    assert denied.status_code == 403

    synced = client.post(
        "/api/v1/models/sync",
        json={"machineIds": ["node-1"], "timeoutSec": 3},
        headers=_headers(client),
    )
    assert synced.status_code == 200
    assert captured == {"machine_ids": ["node-1"], "timeout_s": 3}


def test_model_config_params_returns_complete_params_and_defaults(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    headers = _headers(client, "op")

    for kind in ("stt", "llm", "tts"):
        card = db_session.query(MdlCard).filter_by(kind=kind).first()
        assert card is not None, f"seed 缺少 {kind} 模型卡"
        resp = client.get(
            f"/api/v1/models/{card.model_id}/config-params",
            params={"stage": kind},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()["data"]
        assert data["stage"] == kind
        assert data["backend"]
        assert data["params"], f"{kind} 未返回任何可配置参数"
        keys = [p["key"] for p in data["params"]]
        assert len(keys) == len(set(keys)), "参数 key 不得重复"
        assert f"{kind}.backend" in keys
        assert data["defaults"].get(f"{kind}.backend") == data["backend"]

        # 模型标识/连接类公共参数必须自动回填默认值。
        if any(p["name"].lower() == "model_name" for p in data["params"]):
            assert any(k.endswith("model_name") for k in data["defaults"])

    # 未登录 / stage 与模型类型不匹配 / 模型不存在
    card = db_session.query(MdlCard).filter_by(kind="llm").first()
    assert client.get(
        f"/api/v1/models/{card.model_id}/config-params", params={"stage": "llm"}
    ).status_code == 401
    bad_stage = client.get(
        f"/api/v1/models/{card.model_id}/config-params", params={"stage": "tts"}, headers=headers
    )
    assert bad_stage.status_code == 400
    missing = client.get(
        "/api/v1/models/not-a-model/config-params", params={"stage": "llm"}, headers=headers
    )
    assert missing.status_code == 404


def test_model_config_params_fills_provider_base_url_api_key_and_model_name(
    db_session, monkeypatch, tmp_path
):
    from app.models.mdl_registry import MdlBackend, MdlProvider

    client = _client(db_session, monkeypatch, tmp_path)
    headers = _headers(client)
    backend = next(
        b
        for b in db_session.query(MdlBackend).filter_by(kind="llm").all()
        if any(k.endswith("api_key") for k in (b.param_schema or {}))
        and any(k.endswith("base_url") for k in (b.param_schema or {}))
        and any(k.endswith("model_name") for k in (b.param_schema or {}))
    )
    db_session.add(
        MdlProvider(
            provider_id="cfg-provider",
            name="cfg provider",
            type="cloud",
            apikey="sk-test-key",
            baseurl="https://example.test/v1",
        )
    )
    db_session.add(
        MdlCard(
            model_id="cfg-model",
            name="cfg model",
            kind="llm",
            backend_name=backend.backend_name,
            provider_id="cfg-provider",
            repo_id="vendor/model-x",
            default_load_params={},
        )
    )
    db_session.commit()

    data = client.get(
        "/api/v1/models/cfg-model/config-params", params={"stage": "llm"}, headers=headers
    ).json()["data"]
    defaults = data["defaults"]
    by_leaf = {p["name"]: p["key"] for p in data["params"]}
    assert defaults[by_leaf["backend"]] == data["backend"]
    assert defaults[by_leaf["model_name"]] == "vendor/model-x"
    assert any(
        leaf.endswith("base_url") and defaults.get(key) == "https://example.test/v1"
        for leaf, key in by_leaf.items()
    )
    assert any(
        leaf.endswith("api_key") and defaults.get(key) == "sk-test-key"
        for leaf, key in by_leaf.items()
    )


def test_tts_default_voices_are_written_into_the_voice_table(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    card = db_session.query(MdlCard).filter_by(kind="tts").first()
    assert card is not None
    model_id = card.model_id

    from app.models.bas_voice import BasVoice

    # 已存在的同名音色（用户改过语言）只补 model_id，不覆盖。
    db_session.add(
        BasVoice(
            id="01existingvoice0000000000",
            name="Cherry",
            source="clone",
            backend="qwen3",
            language="en",
            model_id=None,
            status="ready",
            created_by="alice",
        )
    )
    db_session.commit()

    body = {"defaultVoices": ["Aiden", "Cherry"], "defaultVoiceLanguage": "zh"}
    assert client.put(f"/api/v1/models/{model_id}", json=body, headers=_headers(client)).status_code == 200
    db_session.expire_all()

    aiden = db_session.query(BasVoice).filter_by(name="Aiden").one()
    assert (aiden.model_id, aiden.source, aiden.status) == (model_id, "builtin", "ready")
    cher = db_session.query(BasVoice).filter_by(name="Cherry").one()
    assert (cher.model_id, cher.language, cher.source) == (model_id, "en", "clone")

    # 幂等：再次保存不重复建行。
    client.put(f"/api/v1/models/{model_id}", json=body, headers=_headers(client))
    db_session.expire_all()
    assert db_session.query(BasVoice).filter_by(name="Aiden").count() == 1


def test_service_crud_and_sync_endpoint(db_session, monkeypatch, tmp_path):
    client = _client(db_session, monkeypatch, tmp_path)
    headers = _headers(client)

    created = client.post(
        "/api/v1/services",
        json={"serviceId": "svc-1", "machineId": "node-1", "kind": "pipeline", "engine": "qwen3", "port": 8765},
        headers=headers,
    )
    assert created.status_code == 200
    assert client.put(
        "/api/v1/services/svc-1", json={"state": "draining"}, headers=headers
    ).status_code == 200
    assert client.get("/api/v1/services/svc-1", headers=headers).json()["data"]["state"] == "draining"

    from app.routers import mdl_models as models_router

    monkeypatch.setattr(
        models_router.sync_service, "sync_all", lambda db: {"ok": True, "degraded": [], "summary": {}}
    )
    synced = client.post("/api/v1/models/sync", headers=headers)
    assert synced.status_code == 200
    assert synced.json()["data"]["ok"] is True

    assert client.delete("/api/v1/services/svc-1", headers=headers).status_code == 200
    assert client.get("/api/v1/services/svc-1", headers=headers).status_code == 404
