from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import console as console_settings
from app.db.database import get_db
from app.main import create_app
from app.repositories.bas_user_repository import BasUserRepository
from app.services import publish_flow_service
from app.services.auth_service import hash_password

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "parameter-catalog.min.yaml"

PROFILE_YAML = """\
schema_version: 1
runtime:
  log_level: info
blocks:
  vad-main: {kind: vad, backend: silero, settings: {min_silence_ms: 700}}
  stt-main: {kind: stt, backend: whisper}
  llm-main: {kind: llm, backend: chat-completions}
  tts-main: {kind: tts, backend: kokoro}
pipelines:
  prod:
    stages: {vad: vad-main, stt: stt-main, llm: llm-main, tts: tts-main}
    num_pipelines: 1
"""


def test_legacy_profile_draft_post_is_gone(
    db_session, monkeypatch, tmp_path, seed_catalog, seed_profile
):
    config = tmp_path / "config"
    config.mkdir()
    (config / "prod.yaml").write_text(PROFILE_YAML, encoding="utf-8")
    seed_catalog(FIXTURE)
    seed_profile("prod", config / "prod.yaml")

    monkeypatch.setattr(
        publish_flow_service,
        "render",
        lambda profile, values, environ=None: publish_flow_service.Rendered(
            text="schema_version: 1\n",
            values=values,
            applied=sorted(values),
            expected_size=1,
            resolved={"pipelines": [profile]},
        ),
    )
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr(console_settings, "static_dir", str(dist))

    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    BasUserRepository(db_session).create("alice", hash_password("correct-horse"), "admin")
    client = TestClient(app)
    token = client.post(
        "/api/v1/auth/login", json={"username": "alice", "password": "correct-horse"}
    ).json()["data"]
    response = client.post(
        "/api/v1/profiles/prod/draft",
        json={"patch": {"vad.min_silence_ms": 900}},
        headers={"Authorization": f"Bearer {token['accessToken']}"},
    )
    assert response.status_code == 405
