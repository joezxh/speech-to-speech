"""M5 Task F: /pipeline/events (SSE fan-out) + /pipeline/graph (offline proxy)."""

from __future__ import annotations

import asyncio
import json

import httpx

from app.services import pipeline_metrics_service as pms
from app.services import pipeline_validate_service as pvs
from app.services.pipeline_metrics_service import PipelineMetricsHub


def _sse_lines(frame: dict) -> list[str]:
    lines = [f"event: {frame['type']}"]
    if frame.get("seq") is not None:
        lines.append(f"id: {frame['seq']}")
    lines.append("data: " + json.dumps(frame))
    lines.append("")
    return lines


def _auth(client):
    tokens = client.post(
        "/api/v1/auth/login",
        json={"username": "alice", "password": "correct-horse"},
    ).json()["data"]
    return {"Authorization": f"Bearer {tokens['accessToken']}"}


def test_events_requires_auth(client):
    assert client.get("/api/v1/pipeline/events?instance_id=inst").status_code == 401


def test_graph_requires_auth(client):
    assert client.get("/api/v1/pipeline/graph?instance_id=inst").status_code == 401


def test_graph_returns_structured_offline(client, monkeypatch):
    def boom(*a, **k):
        raise httpx.ConnectError("nope")

    monkeypatch.setenv("S2S_INTERNAL_TOKEN", "tok")
    monkeypatch.setattr(pvs.httpx, "get", boom)
    monkeypatch.setattr("app.config.console.pipeline_base_url", "http://engine")
    auth = _auth(client)
    r = client.get("/api/v1/pipeline/graph?instance_id=inst", headers=auth)
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["offline"] is True
    assert data["graph"] is None
    assert data["reason"] == "unreachable"


class _NoopSession:
    def add_all(self, rows):
        pass

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


def test_events_streams_sse_frames(client, monkeypatch):
    run = (
        _sse_lines({"type": "hello", "instance_id": "inst", "boot_id": "b"})
        + _sse_lines(
            {"type": "turn", "kind": "speech_started", "seq": 1,
             "conn_id": "c", "turn_id": "t"}
        )
    )

    async def opener(instance_id, last_seq):
        for line in run:
            yield line
        await asyncio.Event().wait()  # block until the feed is cancelled on disconnect

    hub = PipelineMetricsHub(stream_opener=opener, session_factory=lambda: _NoopSession())
    pms.set_hub_for_testing(hub)
    try:
        auth = _auth(client)
        with client.stream(
            "GET", "/api/v1/pipeline/events?instance_id=inst", headers=auth
        ) as resp:
            assert resp.status_code == 200
            assert resp.headers["content-type"].startswith("text/event-stream")
            seen: list[str] = []
            for raw in resp.iter_lines():
                line = raw.decode("utf-8") if isinstance(raw, bytes) else raw
                seen.append(line)
                if "speech_started" in line:
                    break
            text = "\n".join(seen)
            assert "event: hello" in text
            assert "speech_started" in text
    finally:
        pms.set_hub_for_testing(None)
