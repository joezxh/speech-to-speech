"""W5 contract tests for the /internal/kv-probe/* observability routes.

Covers fail-closed token auth, the default-off empty state, the degraded
pending-config PATCH path (no live manager), the live-manager PATCH path, and
the SSE route auth gate. Mirrors tests/test_internal_endpoints.py fixtures.
"""

from __future__ import annotations

from threading import Event

import pytest
from fastapi.testclient import TestClient

from speech_to_speech.api.openai_realtime.websocket_router import create_app
from speech_to_speech.arguments_classes.streaming_kv_probe_arguments import (
    KV_PROBE_FIELD_NAMES,
    kv_probe_default_config,
)
from speech_to_speech.pipeline.kv_probe_manager import (
    KVProbeManager,
    get_manager,
    take_pending_config,
    unregister_manager,
)
from speech_to_speech.pipeline.kv_probe_observability import (
    reset_probe_broker,
    reset_probe_ring,
)

TOKEN_HEADERS = {"Authorization": "Bearer tok"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("S2S_INTERNAL_TOKEN", "tok")
    # Isolate process globals from other test modules.
    unregister_manager(None)
    take_pending_config()
    reset_probe_broker()
    reset_probe_ring()
    with TestClient(create_app([], Event())) as test_client:
        yield test_client
    live = get_manager()
    if live is not None:
        live.stop()
    unregister_manager(None)
    take_pending_config()
    reset_probe_broker()
    reset_probe_ring()


# ── auth ────────────────────────────────────────────────────────────────────


def test_state_missing_token_is_fail_closed(client, monkeypatch):
    monkeypatch.delenv("S2S_INTERNAL_TOKEN", raising=False)
    response = client.get("/internal/kv-probe/state")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "internal_token_missing"


def test_state_wrong_token_is_401(client):
    response = client.get("/internal/kv-probe/state", headers={"Authorization": "Bearer nope"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_config_and_stream_share_auth_gate(client, monkeypatch):
    monkeypatch.delenv("S2S_INTERNAL_TOKEN", raising=False)
    assert client.get("/internal/kv-probe/config").status_code == 503
    assert client.patch("/internal/kv-probe/config", json={}).status_code == 503
    assert client.get("/internal/kv-probe/stream").status_code == 503


# ── default-off state/config ────────────────────────────────────────────────


def test_state_empty_when_manager_absent(client):
    response = client.get("/internal/kv-probe/state", headers=TOKEN_HEADERS)
    assert response.status_code == 200
    body = response.json()
    assert body["enabled"] is False
    assert body["controls_turn_active"] is False
    assert body["stats"] is None
    assert body["events"] == []
    assert body["sessions"] == []
    assert set(body["config"]) == set(KV_PROBE_FIELD_NAMES)
    assert body["config"] == kv_probe_default_config()


def test_state_invalid_limit_is_422_and_out_of_range_is_clamped(client):
    bad = client.get(
        "/internal/kv-probe/state?limit=not-an-int",
        headers=TOKEN_HEADERS,
    )
    assert bad.status_code == 422

    huge = client.get(
        "/internal/kv-probe/state?limit=999999",
        headers=TOKEN_HEADERS,
    )
    assert huge.status_code == 200
    assert huge.json()["events"] == []


def test_config_get_returns_defaults_when_absent(client):
    response = client.get("/internal/kv-probe/config", headers=TOKEN_HEADERS)
    assert response.status_code == 200
    config = response.json()
    assert config["enable_streaming_kv_probe"] is False
    assert config["kv_probe_bridge_url"] == "http://127.0.0.1:8080"
    assert len(config) == len(KV_PROBE_FIELD_NAMES)


# ── PATCH degraded path (no live manager) ──────────────────────────────────


def test_patch_persists_hot_fields_and_requires_restart_for_enable(client):
    response = client.patch(
        "/internal/kv-probe/config",
        headers=TOKEN_HEADERS,
        json={"kv_probe_throttle_ms": 300, "enable_streaming_kv_probe": True},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["applied"] == ["kv_probe_throttle_ms"]
    assert body["failed"] == [
        {"field": "enable_streaming_kv_probe", "reason": "restart_required"}
    ]

    config = client.get("/internal/kv-probe/config", headers=TOKEN_HEADERS).json()
    assert config["kv_probe_throttle_ms"] == 300
    # Pending overlay must not flip the default-off switch.
    assert config["enable_streaming_kv_probe"] is False


def test_patch_accepts_kv_probe_envelope(client):
    response = client.patch(
        "/internal/kv-probe/config",
        headers=TOKEN_HEADERS,
        json={"kv_probe": {"kv_probe_min_interval_ms": 55}},
    )
    assert response.status_code == 200
    assert response.json()["applied"] == ["kv_probe_min_interval_ms"]
    assert response.json()["failed"] == []


def test_patch_rejects_unknown_and_invalid_values(client):
    response = client.patch(
        "/internal/kv-probe/config",
        headers=TOKEN_HEADERS,
        json={
            "not_a_real_field": 1,
            "kv_probe_throttle_ms": "fast",
            "kv_backchannel_threshold": 1.7,
        },
    )
    assert response.status_code == 200
    body = response.json()
    failed = {item["field"]: item["reason"] for item in body["failed"]}
    assert "not_a_real_field" in failed
    assert failed["kv_probe_throttle_ms"].startswith("invalid_value")
    assert failed["kv_backchannel_threshold"].startswith("invalid_value")
    assert body["applied"] == []


def test_patch_rejects_non_object_body(client):
    response = client.patch(
        "/internal/kv-probe/config",
        headers={**TOKEN_HEADERS, "Content-Type": "application/json"},
        content=b"[1, 2, 3]",
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request_error"


# ── live manager path ───────────────────────────────────────────────────────


def test_state_and_patch_with_live_manager(client):
    manager = KVProbeManager(kv_probe_default_config())
    manager.start()
    try:
        response = client.get("/internal/kv-probe/state?limit=50", headers=TOKEN_HEADERS)
        assert response.status_code == 200
        body = response.json()
        assert body["enabled"] is True
        assert body["controls_turn_active"] is False
        assert set(body["config"]) == set(KV_PROBE_FIELD_NAMES)
        assert body["events"] == []
        assert "count" in body["stats"]

        patched = client.patch(
            "/internal/kv-probe/config",
            headers=TOKEN_HEADERS,
            json={"kv_probe_ring_size": 500, "unknown": 1},
        ).json()
        assert patched["applied"] == ["kv_probe_ring_size"]
        assert patched["failed"] == [{"field": "unknown", "reason": "unknown_field"}]
        assert client.get("/internal/kv-probe/config", headers=TOKEN_HEADERS).json()[
            "kv_probe_ring_size"
        ] == 500
    finally:
        manager.stop()


# ── SSE route ───────────────────────────────────────────────────────────────


def test_stream_wrong_token_is_401(client):
    response = client.get("/internal/kv-probe/stream", headers={"Authorization": "Bearer x"})
    assert response.status_code == 401
