"""管线模板绑定工作台 API（模型/服务映射 + 推荐参数 + 全局参数目录）。

覆盖：种子模板绑定形状与推荐计算、env 占位保留、模型 PUT 回写文档 +
revision CAS、服务 PUT 独立于 revision、一键应用推荐（model:*/service:*/
global:*）、scene 透传、v1 空绑定、删除清理绑定行、operator 权限边界。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import console as console_settings
from app.db.database import get_db
from app.main import create_app
from app.models.bas_cluster import BasCluster
from app.models.bas_machine import BasMachine
from app.models.pipe_binding import PipePipelineModel, PipePipelineService
from app.repositories.bas_user_repository import BasUserRepository
from app.services import seed_service
from app.services.auth_service import hash_password, throttle

TEMPLATE_URL = "/api/v1/pipeline/templates"


def _doc(blocks: dict, *, nodes: dict | None = None, options: dict | None = None) -> dict:
    return {
        "schema_version": 2,
        "models": {},
        "blocks": blocks,
        "nodes": nodes or {},
        "runtime": {"server": {"host": "0.0.0.0", "port": 8765}},
        "pipelines": {
            "prod": {
                "stages": {bid: bid for bid in blocks},
                "num_pipelines": 1,
                "options": options or {},
            }
        },
    }


STT_BLOCK = {
    "kind": "stt",
    "backend": "sense-voice",
    "settings": {
        "sense_voice_stt_model_name": {"env": "S2S_SENSEVOICE_MODEL_DIR"},
        "sense_voice_stt_device": "cpu",
        "sense_voice_stt_language": "auto",
    },
}
LLM_BLOCK = {
    "kind": "llm",
    "backend": "chat-completions",
    "settings": {
        "model_name": "Qwen3-8B",
        "responses_api_base_url": {"env": "BASE_URL"},
        "responses_api_api_key": {"env": "API_KEY"},
        "responses_api_stream": False,
        "stream_batch_sentences": 3,
        "responses_api_reasoning_effort": "high",
    },
}


@pytest.fixture
def client(db_session, monkeypatch, tmp_path):
    from app.services import pipe_validate_service

    config = tmp_path / "config"
    config.mkdir()
    monkeypatch.setattr(console_settings, "param_config_dir", str(config))
    monkeypatch.setattr(
        pipe_validate_service,
        "get_catalog",
        lambda: {"engine_version": "test", "node_types": [], "backends": [], "constraints": []},
    )
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))

    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    throttle._hits.clear()
    BasUserRepository(db_session).create("alice", hash_password("correct-horse"), "admin")
    BasUserRepository(db_session).create("bob", hash_password("correct-horse"), "operator")
    # 服务种子需要 machine 父行；真实种子同时提供卡片/后端/服务/模板。
    db_session.add(BasCluster(name="default"))
    db_session.flush()
    db_session.add(
        BasMachine(machine_id="pipeline-1", cluster_id="default", addr="http://127.0.0.1:8765", state="ok")
    )
    db_session.commit()
    seed_service.apply_seeds(db_session, seed_service.DEFAULT_SEED_DIR)
    return TestClient(app)


def _auth(client, username="alice"):
    tokens = client.post(
        "/api/v1/auth/login", json={"username": username, "password": "correct-horse"}
    ).json()["data"]
    return {"Authorization": f"Bearer {tokens['accessToken']}"}


def _create(client, h, name, document, scene=None):
    resp = client.post(
        TEMPLATE_URL,
        json={"name": name, "document": document, "scene": scene},
        headers=h,
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def _seeded(client, h, name):
    rows = client.get(TEMPLATE_URL, headers=h).json()["data"]
    return next(r for r in rows if r["name"] == name)


def _bindings(client, h, template_id):
    resp = client.get(f"{TEMPLATE_URL}/{template_id}/bindings", headers=h)
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def test_seeded_meeting_template_bindings(client):
    h = _auth(client)
    tpl = _seeded(client, h, "Meeting baseline v2")
    assert tpl["scene"] == "meeting"
    data = _bindings(client, h, tpl["id"])
    assert data["revision"] == 1 and data["scene"] == "meeting"

    models = {m["blockId"]: m for m in data["models"]}
    assert set(models) == {"vad", "stt", "llm", "tts"}
    assert models["vad"]["modelId"] is None  # firered 无卡片
    assert models["stt"]["modelId"] == "sensevoice-small"
    assert models["stt"]["card"]["modelId"] == "sensevoice-small"
    assert models["llm"]["modelId"] == "openai-chat-completions"
    assert models["tts"]["modelId"] == "qwen3-tts-1.7b-customvoice"
    # env 占位保留；场景预设 zh 命中 → stt 无偏离。
    assert models["stt"]["recommended"]["sense_voice_stt_model_name"] == {"env": "S2S_SENSEVOICE_MODEL_DIR"}
    assert models["stt"]["recommended"]["sense_voice_stt_language"] == "zh"
    assert models["stt"]["offCount"] == 0
    # llm 故意偏离：reasoning_effort high / batch 3 / stream False，以及
    # model_name 与绑定卡 default_load_params 推荐值不同（MODEL_ENV 已不含
    # model_name——它与平台参数 llm.model_name 同源，推荐回落到卡片）。
    assert models["llm"]["offCount"] == 5

    services = {s["target"]: s for s in data["services"]}
    assert set(services) == {"@process", "vad", "stt", "llm", "tts", "diarization", "visemes"}
    assert services["@process"]["serviceId"] == "endpoint.realtime.ws"
    assert services["@process"]["offCount"] == 1  # log_level debug
    assert services["vad"]["offCount"] == 1  # thresh 0.5
    assert services["stt"]["offCount"] == 1  # language auto
    assert services["diarization"]["offCount"] == 1  # device cpu
    assert services["visemes"]["offCount"] == 0

    assert len(data["globals"]) == 13
    g = {item["key"]: item for item in data["globals"]}
    # 显存预算推导：0.4 + 3.4 = 3.8 GB → floor(80*0.85/3.8) = 17。
    assert data["vram"] == {"totalGb": pytest.approx(3.8), "budgetGb": 80}
    assert g["num_pipelines"]["recommended"] == 17
    assert g["num_pipelines"]["current"] == 1 and g["num_pipelines"]["off"] is True
    assert g["log_level"]["current"] == "debug" and g["log_level"]["off"] is True
    assert data["offCount"] > 0


def test_bindings_fields_and_service_candidates(client):
    h = _auth(client)
    tpl = _seeded(client, h, "Meeting baseline v2")
    data = _bindings(client, h, tpl["id"])
    stt = next(m for m in data["models"] if m["blockId"] == "stt")
    field = next(f for f in stt["fields"] if f["rk"] == "sense_voice_stt_device")
    assert field["key"] == "sense_voice_stt.sense_voice_stt_device"
    assert field["type"] == "string" and field["default"] == "cuda"

    services = {s["target"]: s for s in data["services"]}
    assert [c["serviceId"] for c in services["vad"]["candidates"]] == ["component.vad.firered"]
    assert "component.voiceprint.qwen3-speaker" in [c["serviceId"] for c in services["diarization"]["candidates"]]
    assert "endpoint.audio.visemes" in [c["serviceId"] for c in services["visemes"]["candidates"]]
    assert "endpoint.realtime.ws" in [c["serviceId"] for c in services["@process"]["candidates"]]

    lab = _seeded(client, h, "Experimental SER hook")
    lab_data = _bindings(client, h, lab["id"])
    lab_services = {s["target"]: s for s in lab_data["services"]}
    assert lab_services["frame_extractor"]["candidates"] == []
    assert [c["serviceId"] for c in lab_services["vision_captioner"]["candidates"]] == ["component.ser.sense-voice"]


def test_model_binding_put_writes_doc_and_revision(client):
    h = _auth(client)
    tpl = _create(client, h, "bind-model", _doc({"stt": STT_BLOCK}))
    params = {
        "sense_voice_stt_model_name": {"env": "S2S_SENSEVOICE_MODEL_DIR"},
        "sense_voice_stt_device": "cuda",
        "sense_voice_stt_language": "zh",
    }
    resp = client.put(
        f"{TEMPLATE_URL}/{tpl['id']}/bindings/models/stt",
        json={"modelId": "sensevoice-small", "params": params, "revision": 1},
        headers=h,
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["revision"] == 2
    stt = next(m for m in data["models"] if m["blockId"] == "stt")
    assert stt["modelId"] == "sensevoice-small" and stt["offCount"] == 0
    # 文档 settings 被回写（单一事实源）。
    got = client.get(f"{TEMPLATE_URL}/{tpl['id']}", headers=h).json()["data"]
    assert got["document"]["blocks"]["stt"]["settings"] == params
    assert got["revision"] == 2

    stale = client.put(
        f"{TEMPLATE_URL}/{tpl['id']}/bindings/models/stt",
        json={"modelId": None, "params": params, "revision": 1},
        headers=h,
    )
    assert stale.status_code == 409 and stale.json()["code"] == "revision_conflict"

    mismatch = client.put(
        f"{TEMPLATE_URL}/{tpl['id']}/bindings/models/stt",
        json={"modelId": "qwen3-tts-1.7b-customvoice", "params": params, "revision": 2},
        headers=h,
    )
    assert mismatch.status_code == 400 and mismatch.json()["code"] == "model_backend_mismatch"

    missing = client.put(
        f"{TEMPLATE_URL}/{tpl['id']}/bindings/models/nope",
        json={"modelId": None, "params": {}, "revision": 2},
        headers=h,
    )
    assert missing.status_code == 404


def test_service_binding_put_independent_of_revision(client):
    h = _auth(client)
    tpl = _create(client, h, "bind-svc", _doc({"stt": STT_BLOCK}))
    resp = client.put(
        f"{TEMPLATE_URL}/{tpl['id']}/bindings/services/@process",
        json={
            "serviceId": "endpoint.realtime.ws",
            "params": {"server_port": 9000, "livekit_worker_enabled": True, "log_level": "info"},
        },
        headers=h,
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["revision"] == 1  # 服务参数不触碰文档
    proc = next(s for s in data["services"] if s["target"] == "@process")
    assert proc["serviceId"] == "endpoint.realtime.ws"
    assert proc["params"]["server_port"] == 9000 and proc["offCount"] == 1

    mismatch = client.put(
        f"{TEMPLATE_URL}/{tpl['id']}/bindings/services/stt",
        json={"serviceId": "component.vad.firered", "params": {}},
        headers=h,
    )
    assert mismatch.status_code == 400 and mismatch.json()["code"] == "service_target_mismatch"

    missing = client.put(
        f"{TEMPLATE_URL}/{tpl['id']}/bindings/services/nope",
        json={"serviceId": None, "params": {}},
        headers=h,
    )
    assert missing.status_code == 404

    unbind = client.put(
        f"{TEMPLATE_URL}/{tpl['id']}/bindings/services/@process",
        json={"serviceId": None, "params": {}},
        headers=h,
    )
    proc = next(s for s in unbind.json()["data"]["services"] if s["target"] == "@process")
    assert proc["serviceId"] is None and proc["recommended"] == {}


def test_apply_recommended_model_star(client):
    h = _auth(client)
    tpl = _create(client, h, "apply-model", _doc({"stt": STT_BLOCK, "llm": LLM_BLOCK}))
    resp = client.post(
        f"{TEMPLATE_URL}/{tpl['id']}/bindings/apply-recommended",
        json={"ctx": "model:*", "revision": 1},
        headers=h,
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["revision"] == 2
    models = {m["blockId"]: m for m in data["models"]}
    assert models["stt"]["params"]["sense_voice_stt_device"] == "cuda"
    assert models["stt"]["params"]["sense_voice_stt_language"] == "zh"
    assert models["stt"]["params"]["sense_voice_stt_model_name"] == {"env": "S2S_SENSEVOICE_MODEL_DIR"}
    assert models["llm"]["params"]["responses_api_stream"] is True
    assert models["llm"]["params"]["stream_batch_sentences"] == 1
    assert models["llm"]["params"]["responses_api_reasoning_effort"] == ""
    assert all(m["offCount"] == 0 for m in data["models"])

    no_rev = client.post(
        f"{TEMPLATE_URL}/{tpl['id']}/bindings/apply-recommended",
        json={"ctx": "model:*"},
        headers=h,
    )
    assert no_rev.status_code == 409 and no_rev.json()["code"] == "revision_conflict"


def test_apply_recommended_service_and_global(client):
    h = _auth(client)
    tpl = _create(client, h, "apply-svc-global", _doc({"stt": STT_BLOCK}))
    # 绑定卡片 → 显存 0.4 GB → num_pipelines 推荐 floor(68/0.4)=170。
    client.put(
        f"{TEMPLATE_URL}/{tpl['id']}/bindings/models/stt",
        json={
            "modelId": "sensevoice-small",
            "params": {
                "sense_voice_stt_model_name": {"env": "S2S_SENSEVOICE_MODEL_DIR"},
                "sense_voice_stt_device": "cuda",
                "sense_voice_stt_language": "zh",
            },
            "revision": 1,
        },
        headers=h,
    )
    client.put(
        f"{TEMPLATE_URL}/{tpl['id']}/bindings/services/@process",
        json={
            "serviceId": "endpoint.realtime.ws",
            "params": {"server_port": 9000, "livekit_worker_enabled": False, "log_level": "debug"},
        },
        headers=h,
    )
    svc = client.post(
        f"{TEMPLATE_URL}/{tpl['id']}/bindings/apply-recommended",
        json={"ctx": "service:*"},
        headers=h,
    )
    assert svc.status_code == 200, svc.text
    data = svc.json()["data"]
    assert data["revision"] == 2  # service:* 不触碰文档
    proc = next(s for s in data["services"] if s["target"] == "@process")
    assert proc["params"] == {"server_port": 8765, "livekit_worker_enabled": True, "log_level": "info"}
    assert proc["offCount"] == 0

    glob = client.post(
        f"{TEMPLATE_URL}/{tpl['id']}/bindings/apply-recommended",
        json={"ctx": "global:*", "revision": 2},
        headers=h,
    )
    assert glob.status_code == 200, glob.text
    data = glob.json()["data"]
    assert data["revision"] == 3
    assert all(not g["off"] for g in data["globals"])
    got = client.get(f"{TEMPLATE_URL}/{tpl['id']}", headers=h).json()["data"]
    doc = got["document"]
    assert doc["runtime"]["log_level"] == "info"
    assert doc["runtime"]["livekit_worker"]["enabled"] is True
    assert doc["pipelines"]["prod"]["num_pipelines"] == 170
    assert doc["pipelines"]["prod"]["options"]["detect_llm_output_language"] is True
    assert doc["pipelines"]["prod"]["options"]["enable_live_transcription"] is False

    bad = client.post(
        f"{TEMPLATE_URL}/{tpl['id']}/bindings/apply-recommended",
        json={"ctx": "bogus:*", "revision": 3},
        headers=h,
    )
    assert bad.status_code == 400 and bad.json()["code"] == "invalid_context"


def test_scene_roundtrip_and_v1_empty_bindings(client):
    h = _auth(client)
    tpl = _create(client, h, "scene-tpl", _doc({"stt": STT_BLOCK}), scene="edge")
    assert tpl["scene"] == "edge"
    assert _bindings(client, h, tpl["id"])["scene"] == "edge"
    updated = client.put(
        f"{TEMPLATE_URL}/{tpl['id']}",
        json={
            "name": "scene-tpl",
            "document": _doc({"stt": STT_BLOCK}),
            "revision": 1,
            "scene": "visual",
        },
        headers=h,
    )
    assert updated.json()["data"]["scene"] == "visual"

    v1 = _create(
        client, h, "legacy-v1", {"schema_version": 1, "pipelines": {"prod": {"stages": {}}}}
    )
    data = _bindings(client, h, v1["id"])
    assert data["models"] == [] and data["services"] == [] and data["globals"] == []
    assert data["offCount"] == 0


def test_delete_cleans_binding_rows(client, db_session):
    h = _auth(client)
    tpl = _create(client, h, "del-bindings", _doc({"stt": STT_BLOCK}))
    assert db_session.scalars(
        select(PipePipelineModel).where(PipePipelineModel.pipeline_id == tpl["id"])
    ).all()
    assert db_session.scalars(
        select(PipePipelineService).where(PipePipelineService.pipeline_id == tpl["id"])
    ).all()
    assert client.delete(f"{TEMPLATE_URL}/{tpl['id']}", headers=h).status_code == 200
    assert db_session.scalars(
        select(PipePipelineModel).where(PipePipelineModel.pipeline_id == tpl["id"])
    ).all() == []
    assert db_session.scalars(
        select(PipePipelineService).where(PipePipelineService.pipeline_id == tpl["id"])
    ).all() == []


def test_operator_can_query_bindings_but_not_write(client):
    h = _auth(client)
    tpl = _seeded(client, h, "Meeting baseline v2")
    q = _auth(client, "bob")
    assert client.get(f"{TEMPLATE_URL}/{tpl['id']}/bindings", headers=q).status_code == 200
    denied = client.put(
        f"{TEMPLATE_URL}/{tpl['id']}/bindings/models/stt",
        json={"modelId": None, "params": {}, "revision": 1},
        headers=q,
    )
    assert denied.status_code == 403
    denied_apply = client.post(
        f"{TEMPLATE_URL}/{tpl['id']}/bindings/apply-recommended",
        json={"ctx": "service:*"},
        headers=q,
    )
    assert denied_apply.status_code == 403