"""M5 Task B: HTTP contract for GET /internal/metrics/stream (spec §6.2).

Auth mirrors the sibling /internal/* routes (fail-closed S2S_INTERNAL_TOKEN).
The stream itself is infinite in production, so the streaming test reads only
until the hello + graph frames arrive, then closes the response.
"""

from __future__ import annotations

from threading import Event

import pytest
from fastapi.testclient import TestClient

from speech_to_speech.api.openai_realtime.websocket_router import create_app

GRAPH = {
    "spec_hash": "abc123",
    "schema_version": 2,
    "nodes": [],
    "edges": [],
    "expected_divergence": False,
}


@pytest.fixture
def app_with_graph():
    return create_app([], Event(), runtime_graph_provider=lambda: dict(GRAPH))


def test_stream_missing_token_is_fail_closed(app_with_graph, monkeypatch):
    monkeypatch.delenv("S2S_INTERNAL_TOKEN", raising=False)
    client = TestClient(app_with_graph)
    resp = client.get("/internal/metrics/stream")
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "internal_token_missing"


def test_stream_wrong_token_is_401(app_with_graph, monkeypatch):
    monkeypatch.setenv("S2S_INTERNAL_TOKEN", "expected")
    client = TestClient(app_with_graph)
    resp = client.get(
        "/internal/metrics/stream",
        headers={"Authorization": "Bearer nope"},
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"


def test_stream_emits_hello_then_graph(app_with_graph, monkeypatch):
    monkeypatch.setenv("S2S_INTERNAL_TOKEN", "tok")
    client = TestClient(app_with_graph)
    seen_hello = False
    seen_graph = False
    in_graph = False
    raw_lines: list[str] = []
    with client.stream(
        "GET",
        "/internal/metrics/stream",
        headers={"Authorization": "Bearer tok"},
    ) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        assert resp.headers["x-accel-buffering"] == "no"
        for raw in resp.iter_lines():
            line = raw.decode("utf-8") if isinstance(raw, bytes) else raw
            raw_lines.append(line)
            if line == "event: hello":
                seen_hello = True
            elif line == "event: graph":
                seen_graph = True
                in_graph = True
            elif in_graph and line == "":
                # blank line terminates the graph event; stop reading the
                # otherwise-infinite stream.
                break
    blob = "\n".join(raw_lines)
    assert seen_hello and seen_graph
    assert '"protocol": 1' in blob
    assert '"spec_hash": "abc123"' in blob  # hello carries the running spec_hash
    assert '"replay_buffer": 512' in blob
    assert '"type": "graph"' in blob
