from __future__ import annotations

import io
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.config import console as console_settings
from app.db.database import get_db
from app.main import create_app
from app.repositories.bas_user_repository import BasUserRepository
from app.repositories.draft_repository import CfgDraftRepository
from app.services import bas_voice_service
from app.services.auth_service import hash_password

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "parameter-catalog.min.yaml"

PROFILE_YAML = """\
schema_version: 1
blocks:
  tts-main: {kind: tts, backend: qwen3, settings: {model_name: Qwen3-TTS}}
pipelines:
  prod:
    stages: {tts: tts-main}
    num_pipelines: 1
"""


def _wav(seconds: float = 8.0, *, rate: int = 16000, channels: int = 1) -> bytes:
    with io.BytesIO() as buffer:
        with wave.open(buffer, "wb") as handle:
            handle.setnchannels(channels)
            handle.setsampwidth(2)
            handle.setframerate(rate)
            handle.writeframes(b"\x00\x00" * int(seconds * rate) * channels)
        return buffer.getvalue()


@pytest.fixture
def client(db_session, monkeypatch, tmp_path, seed_catalog, seed_profile):
    config = tmp_path / "config"
    config.mkdir()
    (config / "prod.yaml").write_text(PROFILE_YAML, encoding="utf-8")
    monkeypatch.setattr(console_settings, "voice_data_dir", str(tmp_path / "voices"))

    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))

    # The background task opens its own session; in production that is the same
    # database, in tests it has to be the fixture's engine.
    factory = sessionmaker(bind=db_session.get_bind(), future=True)
    monkeypatch.setattr("app.db.database.SessionLocal", factory)

    # 目录与配置档基底只认数据库——必须在 SessionLocal 被改写之后播种，否则读的是另一个库。
    seed_catalog(FIXTURE)
    seed_profile("prod", config / "prod.yaml")

    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    BasUserRepository(db_session).create("alice", hash_password("correct-horse"), "admin")
    BasUserRepository(db_session).create("bob", hash_password("correct-horse"), "operator")
    return TestClient(app)


def _auth(client, username: str = "alice") -> dict[str, str]:
    tokens = client.post("/api/v1/auth/login", json={"username": username, "password": "correct-horse"}).json()["data"]
    return {"Authorization": f"Bearer {tokens['accessToken']}"}


def _upload(client, monkeypatch, **overrides):
    calls: list[str] = []

    async def fake_run(voice_id, _backend, ref_wav, out_dir):
        calls.append(voice_id)
        return (True, None)

    monkeypatch.setattr("app.services.bas_voice_precompute.run", fake_run)
    form = {
        "name": "嘉嘉",
        "source": "clone",
        "backend": "qwen3",
        "language": "zh",
        "refText": "这是一段用于克隆的逐字转写。",
        "consent": "biometric-ack",
        "retentionDays": "30",
    }
    form.update(overrides)
    files = {"audio": ("ref.wav", _wav(8.0), "audio/wav")}
    response = client.post("/api/v1/voices", data=form, files=files, headers=_auth(client))
    return response, calls


def test_upload_runs_precompute_and_becomes_ready(client, monkeypatch):
    """ggml backend clone: precompute path is required.

    ``needs_precompute()`` now delegates to ``speech_to_speech.voice_precompute``
    — the canonical registry that pairs production (encoders) with consumption
    (handlers).  We mock the registry function to return True here, simulating
    a ggml environment that actually needs .npy precompute artifacts.
    """
    monkeypatch.setattr(console_settings, "voice_precompute_enabled", True)
    monkeypatch.setattr(
        "speech_to_speech.voice_precompute.needs_precompute",
        lambda source, backend: source == "clone" and backend == "qwen3",
    )
    response, calls = _upload(client, monkeypatch)
    assert response.status_code == 201
    data = response.json()["data"]
    assert data["status"] == "precomputing"
    assert data["jobId"] == f"voice-{data['id']}"
    assert calls == [data["id"]]

    detail = client.get(f"/api/v1/voices/{data['id']}", headers=_auth(client)).json()["data"]
    assert detail["status"] == "ready"
    assert detail["precompute"] == {"stage": "done", "progress": 100, "errorCode": None}
    assert detail["refText"] == "这是一段用于克隆的逐字转写。"


def test_upload_clone_goes_directly_ready_on_torch_backend(client, monkeypatch):
    """torch backend clone: ready immediately, no precompute required.

    The registry returns False because ``qwentts_cpp`` is not installed —
    torch runtime encodes ref_audio on the fly and actively rejects
    ref_spk/ref_rvq when ref_audio is present.
    """
    monkeypatch.setattr(console_settings, "voice_precompute_enabled", True)
    monkeypatch.setattr(
        "speech_to_speech.voice_precompute.needs_precompute",
        lambda source, backend: False,  # simulate torch runtime — no encoder registered
    )
    response, calls = _upload(client, monkeypatch)
    assert response.status_code == 201
    data = response.json()["data"]
    assert data["status"] == "ready"  # ← direct ready, no precomputing
    assert calls == []  # ← precompute.run() never called


def test_missing_consent_is_refused_before_anything_else(client, monkeypatch):
    response, _ = _upload(client, monkeypatch, consent="")
    assert response.status_code == 400
    assert response.json()["code"] == "voice_consent_required"


def test_preview_replays_reference_audio_when_present(client, monkeypatch):
    """克隆音色（含 failed）试听 = 回放参考音频。"""
    uploaded, _ = _upload(client, monkeypatch, backend="firered-tts3")
    voice_id = uploaded.json()["data"]["id"]
    response = client.get(f"/api/v1/voices/{voice_id}/preview", headers=_auth(client))
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("audio/wav")
    assert response.content[:4] == b"RIFF"


def test_preview_synthesizes_fixed_text_for_builtin(client, monkeypatch):
    """内置音色没有参考音频，试听走固定示例文本的现场合成。"""
    synthesized: list[str] = []

    async def fake_preview(row):
        synthesized.append(row.name)
        return b"RIFFfake"

    monkeypatch.setattr(bas_voice_service, "synthesize_preview", fake_preview)
    created = client.post(
        "/api/v1/voices",
        data={
            "name": "Aiden",
            "source": "builtin",
            "backend": "qwen3",
            "language": "zh",
            "consent": "biometric-ack",
        },
        headers=_auth(client),
    )
    assert created.status_code == 201
    voice_id = created.json()["data"]["id"]
    response = client.get(f"/api/v1/voices/{voice_id}/preview", headers=_auth(client))
    assert response.status_code == 200
    assert response.content == b"RIFFfake"
    assert synthesized == ["Aiden"]


def test_oversized_audio_is_413_with_the_voice_code(client, monkeypatch):
    monkeypatch.setattr(console_settings, "voice_max_bytes", 256)
    response, _ = _upload(client, monkeypatch)
    assert response.status_code == 413
    assert response.json()["code"] == "voice_too_large"


def test_wrong_sample_rate_is_audio_invalid(client, monkeypatch):
    calls: list[str] = []

    async def fake_run(voice_id, _backend, ref_wav, out_dir):  # pragma: no cover - not reached
        calls.append(voice_id)
        return (True, None)

    monkeypatch.setattr("app.services.bas_voice_precompute.run", fake_run)
    form = {
        "name": "错的采样率",
        "source": "clone",
        "backend": "qwen3",
        "refText": "转写",
        "consent": "biometric-ack",
    }
    response = client.post(
        "/api/v1/voices",
        data=form,
        files={"audio": ("ref.wav", _wav(4.0, rate=44100), "audio/wav")},
        headers=_auth(client),
    )
    assert response.status_code == 400
    assert response.json()["code"] == "voice_audio_invalid"
    assert calls == []


def test_duplicate_name_is_refused_case_insensitively(client, monkeypatch, db_session):
    first, _ = _upload(client, monkeypatch, name="Jiajia")
    assert first.status_code == 201
    second, _ = _upload(client, monkeypatch, name="jiajia")
    assert second.status_code == 409
    assert second.json()["code"] == "voice_name_taken"


def test_delete_refuses_a_voice_a_draft_still_uses(client, monkeypatch, db_session):
    response, _ = _upload(client, monkeypatch)
    voice_id = response.json()["data"]["id"]
    CfgDraftRepository(db_session).put(
        "prod",
        base_version=0,
        patch={"tts.qwen3_tts_ref_spk": f"/app/data/voices/{voice_id}/spk.npy"},
        actor="alice",
    )

    blocked = client.delete(f"/api/v1/voices/{voice_id}", headers=_auth(client))
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "voice_in_use"
    assert blocked.json()["detail"] == [{"field": "profiles", "value": ["prod"]}]

    CfgDraftRepository(db_session).drop("prod")
    freed = client.delete(f"/api/v1/voices/{voice_id}", headers=_auth(client))
    assert freed.status_code == 200


def test_model_id_round_trips_and_model_options_come_from_tts_cards(client, db_session):
    from app.repositories import mdl_registry_repository as models_repo

    models_repo.upsert_card(
        db_session,
        {"id": "qwen3-tts-1.7b", "name": "Qwen3 TTS", "kind": "tts", "backendName": "tts.qwen3"},
    )
    db_session.commit()

    created = client.post(
        "/api/v1/voices",
        data={
            "name": "Aiden",
            "source": "builtin",
            "backend": "qwen3",
            "modelId": "qwen3-tts-1.7b",
            "consent": "biometric-ack",
        },
        headers=_auth(client),
    )
    assert created.status_code == 201
    voice_id = created.json()["data"]["id"]
    detail = client.get(f"/api/v1/voices/{voice_id}", headers=_auth(client)).json()["data"]
    assert detail["modelId"] == "qwen3-tts-1.7b"

    # 只改别的字段时不要顺手解绑。
    renamed = client.patch(
        f"/api/v1/voices/{voice_id}", data={"name": "Aiden2"}, headers=_auth(client)
    )
    assert renamed.status_code == 200
    assert renamed.json()["data"]["modelId"] == "qwen3-tts-1.7b"

    # 编辑可改模型，clearModel 显式解绑（空字符串会被 Form 当作未提供）。
    cleared = client.patch(
        f"/api/v1/voices/{voice_id}", data={"clearModel": "true"}, headers=_auth(client)
    )
    assert cleared.status_code == 200
    assert cleared.json()["data"]["modelId"] == ""

    items = client.get("/api/v1/voices/models", headers=_auth(client)).json()["data"]["items"]
    assert {"modelId": "qwen3-tts-1.7b", "name": "Qwen3 TTS", "backend": "qwen3"} in items


def test_audition_supports_range_requests(client, monkeypatch):
    response, _ = _upload(client, monkeypatch)
    voice_id = response.json()["data"]["id"]
    headers = {**_auth(client), "Range": "bytes=0-99"}
    chunk = client.get(f"/api/v1/voices/{voice_id}/audio", headers=headers)
    assert chunk.status_code == 206
    assert chunk.headers["content-range"].startswith("bytes 0-99/")
    assert chunk.headers["cache-control"] == "no-store"
    assert len(chunk.content) == 100


def test_ggml_backend_skips_precompute_and_keeps_ref_audio(client, monkeypatch, tmp_path):
    (tmp_path / "config" / "prod.yaml").write_text(
        PROFILE_YAML.replace("model_name: Qwen3-TTS", "model_name: Qwen3-TTS\n    qwen3_tts_backend: ggml"),
        encoding="utf-8",
    )
    response, calls = _upload(client, monkeypatch)
    assert response.status_code == 201
    assert response.json()["data"]["status"] == "ready"
    assert calls == []


def test_firered_tts3_clone_voice_is_ready_without_precompute(client, monkeypatch):
    response, calls = _upload(client, monkeypatch, backend="firered-tts3")

    assert response.status_code == 201
    assert response.json()["data"]["status"] == "ready"
    assert calls == []


def test_operator_may_not_delete(client, monkeypatch):
    response, _ = _upload(client, monkeypatch)
    voice_id = response.json()["data"]["id"]
    denied = client.delete(f"/api/v1/voices/{voice_id}", headers=_auth(client, "bob"))
    assert denied.status_code == 403


def test_bind_builtin_resolves_to_session_voice_equal_to_name(client, monkeypatch):
    """POST /voices/{id}/bind: a builtin qwen3 voice binds per-session to its
    name (spec §6.4) and to a speaker patch in draft mode (spec §6.3)."""
    response = client.post(
        "/api/v1/voices",
        data={"name": "Tara", "source": "builtin", "backend": "qwen3", "consent": "biometric-ack"},
        headers=_auth(client),
    )
    assert response.status_code == 201
    voice_id = response.json()["data"]["id"]

    draft = client.post(
        f"/api/v1/voices/{voice_id}/bind",
        json={"backend": "qwen3", "target": "draft"},
        headers=_auth(client),
    )
    assert draft.status_code == 200
    draft_data = draft.json()["data"]
    assert draft_data["compatible"] is True
    assert draft_data["configPatch"] == {"qwen3_tts_speaker": "Tara"}

    sess = client.post(
        f"/api/v1/voices/{voice_id}/bind",
        json={"backend": "qwen3", "target": "session"},
        headers=_auth(client),
    )
    assert sess.status_code == 200
    sess_data = sess.json()["data"]
    assert sess_data["compatible"] is True
    assert sess_data["source"] == "builtin"
    assert sess_data["sessionParams"] == {"audio": {"output": {"voice": "Tara"}}}


def test_bind_firered_clone_session_returns_no_session_voice(client, monkeypatch):
    """firered clone quality depends on ref_text, which the session layer
    cannot carry (spec §6.3): per-session binding returns no_session_voice
    while draft binding (which writes ref_text) stays compatible."""
    uploaded, _ = _upload(client, monkeypatch, backend="firered-tts3")
    assert uploaded.status_code == 201
    voice_id = uploaded.json()["data"]["id"]

    draft = client.post(
        f"/api/v1/voices/{voice_id}/bind",
        json={"backend": "firered-tts3", "target": "draft"},
        headers=_auth(client),
    )
    assert draft.status_code == 200
    assert draft.json()["data"]["compatible"] is True

    sess = client.post(
        f"/api/v1/voices/{voice_id}/bind",
        json={"backend": "firered-tts3", "target": "session"},
        headers=_auth(client),
    )
    assert sess.status_code == 200
    body = sess.json()["data"]
    assert body["compatible"] is False
    assert body["reason"] == "no_session_voice"


def _patch(client, voice_id, *, data=None, audio=None):
    files = {"audio": ("ref.wav", audio, "audio/wav")} if audio is not None else None
    return client.patch(f"/api/v1/voices/{voice_id}", data=data or {}, files=files, headers=_auth(client))


def test_patch_updates_metadata_and_preserves_immutable_fields(client, monkeypatch):
    uploaded, _ = _upload(client, monkeypatch, backend="firered-tts3")
    assert uploaded.status_code == 201
    voice_id = uploaded.json()["data"]["id"]

    patched = _patch(client, voice_id, data={"name": "新名字", "instruct": "新指令"})
    assert patched.status_code == 200
    body = patched.json()["data"]
    assert body["name"] == "新名字"
    assert body["instruct"] == "新指令"
    # source / backend are immutable through an edit
    assert body["source"] == "clone"
    assert body["backend"] == "firered-tts3"

    detail = client.get(f"/api/v1/voices/{voice_id}", headers=_auth(client)).json()["data"]
    assert detail["name"] == "新名字"


def test_patch_audio_swaps_file_and_serves_new_content(client, monkeypatch):
    uploaded, _ = _upload(client, monkeypatch, backend="firered-tts3")
    voice_id = uploaded.json()["data"]["id"]
    before = client.get(f"/api/v1/voices/{voice_id}/audio", headers=_auth(client)).content

    new_audio = _wav(4.0)
    patched = _patch(client, voice_id, audio=new_audio)
    assert patched.status_code == 200
    assert patched.json()["data"]["audioSeconds"] == 4.0

    after = client.get(f"/api/v1/voices/{voice_id}/audio", headers=_auth(client)).content
    assert after == new_audio
    assert after != before


def test_patch_rejects_a_duplicate_name_from_another_voice(client, monkeypatch):
    first, _ = _upload(client, monkeypatch, backend="firered-tts3", name="First")
    second, _ = _upload(client, monkeypatch, backend="firered-tts3", name="Second")
    voice_id = second.json()["data"]["id"]

    conflict = _patch(client, voice_id, data={"name": "First"})
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "voice_name_taken"


def test_patch_qwen3_clone_audio_recomputes_and_cleans_staging(client, monkeypatch):
    """ggml clone audio patch triggers re-precompute; torch clone just swaps ref.wav."""
    monkeypatch.setattr(console_settings, "voice_precompute_enabled", True)
    monkeypatch.setattr(
        "speech_to_speech.voice_precompute.needs_precompute",
        lambda source, backend: source == "clone" and backend == "qwen3",
    )
    uploaded, _ = _upload(client, monkeypatch)  # qwen3 ggml clone → ready via faked create precompute
    voice_id = uploaded.json()["data"]["id"]

    async def fake_run(_voice_id, _backend, _ref_wav, out_dir):
        out = Path(out_dir)
        (out / "spk.npy").write_bytes(b"spk")
        (out / "rvq.npy").write_bytes(b"rvq")
        return (True, None)

    monkeypatch.setattr("app.services.bas_voice_precompute.run", fake_run)
    patched = _patch(client, voice_id, audio=_wav(6.0))
    assert patched.status_code == 200
    body = patched.json()["data"]
    assert body["status"] == "ready"
    assert body["audioSeconds"] == 6.0

    voice_dir = Path(console_settings.voice_data_dir) / voice_id
    assert (voice_dir / "ref.wav").exists()
    assert (voice_dir / "spk.npy").exists()
    assert (voice_dir / "rvq.npy").exists()
    assert not (voice_dir / "_staging").exists()
    assert not (voice_dir / "ref.wav.new").exists()
