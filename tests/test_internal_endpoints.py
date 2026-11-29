"""M2 Task C: contract tests for /internal/validate, /internal/catalog, /internal/graph.

Mirrors the fail-closed token pattern established in
tests/openai_realtime/test_internal_session_update.py.
"""

from __future__ import annotations

from threading import Event

import pytest
from fastapi.testclient import TestClient

from speech_to_speech.api.openai_realtime.websocket_router import create_app

VALID_YAML = """schema_version: 2
blocks:
  vad: {kind: vad, backend: silero}
  stt: {kind: stt, backend: openai}
  llm: {kind: llm, backend: chat-completions}
  tts: {kind: tts, backend: openai}
pipelines:
  primary:
    stages: {vad: vad, stt: stt, llm: llm, tts: tts}
nodes: {}
"""


@pytest.fixture
def client():
    return TestClient(create_app([], Event()))


# ---------------------------------------------------------------------------
# /internal/validate
# ---------------------------------------------------------------------------

def test_validate_missing_token_is_fail_closed(client, monkeypatch):
    monkeypatch.delenv("S2S_INTERNAL_TOKEN", raising=False)
    response = client.post("/internal/validate", json={"yaml_text": VALID_YAML})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "internal_token_missing"


def test_validate_wrong_token_is_401(client, monkeypatch):
    monkeypatch.setenv("S2S_INTERNAL_TOKEN", "expected")
    response = client.post(
        "/internal/validate",
        json={"yaml_text": VALID_YAML},
        headers={"Authorization": "Bearer nope"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_validate_ok_with_token(client, monkeypatch):
    monkeypatch.setenv("S2S_INTERNAL_TOKEN", "tok")
    response = client.post(
        "/internal/validate",
        json={"yaml_text": VALID_YAML},
        headers={"Authorization": "Bearer tok"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["supported_schema"] == [1, 2]
    assert all(d["level"] != "error" for d in body["diagnostics"])


def test_validate_missing_yaml_text_is_400(client, monkeypatch):
    monkeypatch.setenv("S2S_INTERNAL_TOKEN", "tok")
    response = client.post(
        "/internal/validate",
        json={},
        headers={"Authorization": "Bearer tok"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request_error"


# ---------------------------------------------------------------------------
# /internal/catalog
# ---------------------------------------------------------------------------

def test_catalog_missing_token_is_fail_closed(client, monkeypatch):
    monkeypatch.delenv("S2S_INTERNAL_TOKEN", raising=False)
    assert client.get("/internal/catalog").status_code == 503


def test_catalog_shape_with_token(client, monkeypatch):
    monkeypatch.setenv("S2S_INTERNAL_TOKEN", "tok")
    response = client.get("/internal/catalog", headers={"Authorization": "Bearer tok"})
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"engine_version", "node_types", "backends", "constraints"}
    assert body["engine_version"]
    assert len(body["node_types"]) >= 4


# ---------------------------------------------------------------------------
# /internal/graph
# ---------------------------------------------------------------------------

def test_graph_missing_token_is_fail_closed(monkeypatch):
    monkeypatch.delenv("S2S_INTERNAL_TOKEN", raising=False)
    client = TestClient(create_app([], Event(), runtime_graph_provider=lambda: {"x": 1}))
    response = client.get("/internal/graph")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "internal_token_missing"


def test_graph_no_provider_is_503(monkeypatch):
    monkeypatch.setenv("S2S_INTERNAL_TOKEN", "tok")
    client = TestClient(create_app([], Event()))  # no provider wired
    response = client.get("/internal/graph", headers={"Authorization": "Bearer tok"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "graph_unavailable"


def test_graph_with_provider_returns_snapshot(monkeypatch):
    monkeypatch.setenv("S2S_INTERNAL_TOKEN", "tok")
    snapshot = {"spec_hash": "abc", "boot_id": "boot", "schema_version": 2, "nodes": [], "edges": []}
    client = TestClient(create_app([], Event(), runtime_graph_provider=lambda: snapshot))
    response = client.get("/internal/graph", headers={"Authorization": "Bearer tok"})
    assert response.status_code == 200
    assert response.json() == snapshot


def test_graph_provider_returning_none_is_503(monkeypatch):
    monkeypatch.setenv("S2S_INTERNAL_TOKEN", "tok")
    client = TestClient(create_app([], Event(), runtime_graph_provider=lambda: None))
    response = client.get("/internal/graph", headers={"Authorization": "Bearer tok"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "graph_unavailable"


# ---------------------------------------------------------------------------
# Regression: refactoring the shared auth helper must not break the existing
# /internal/sessions/update fail-closed behavior.
# ---------------------------------------------------------------------------

def test_sessions_update_still_fail_closed_after_refactor(client, monkeypatch):
    monkeypatch.delenv("S2S_INTERNAL_TOKEN", raising=False)
    response = client.post("/internal/sessions/update", json={"scope": "all", "session": {}})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "internal_token_missing"
