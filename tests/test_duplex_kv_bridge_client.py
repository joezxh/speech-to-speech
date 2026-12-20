"""Tests for the DuplexKit HTTP/SSE bridge client against a local stub server.

No network access beyond 127.0.0.1 ephemeral ports; the stub runs in a
background daemon thread via :class:`http.server.ThreadingHTTPServer`.
"""

from __future__ import annotations

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from speech_to_speech.LLM.duplex_kv_bridge_client import (
    DuplexKVBridgeClient,
    KVBridgeStatusError,
    KVBridgeUnavailable,
)


class StubState:
    def __init__(self) -> None:
        self.last_push_body: dict | None = None
        self.request_count = 0


def make_handler(state: StubState):
    class StubHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_args):  # silence test server stderr
            return

        def _send_json(self, code: int, payload: dict) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length", "0") or 0)
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            try:
                return json.loads(raw.decode("utf-8"))
            except Exception:
                return {}

        def do_GET(self):  # noqa: N802 - stdlib naming
            state.request_count += 1
            if self.path == "/health":
                self._send_json(200, {"ok": True, "model": "stub-kv-brain"})
            elif self.path == "/v1/duplex/profile":
                self._send_json(200, {"model": "stub", "steps": 8, "routes": ["push_probe"]})
            else:
                self._send_json(404, {"error": "not found", "path": self.path})

        def do_POST(self):  # noqa: N802
            state.request_count += 1
            body = self._read_json()
            path = self.path.split("?", 1)[0]

            if path == "/v1/duplex/reset":
                self._send_json(200, {"reset": True, "persona_prompt": body.get("persona_prompt")})
                return

            if path == "/v1/duplex/turn/push_probe":
                state.last_push_body = body
                self._send_json(
                    200,
                    {
                        "probed": True,
                        "n_rows": 12,
                        "pos0": 4,
                        "p_w": 0.05,
                        "p_b": 0.91,
                        "p_s": 0.03,
                        "p_i": 0.01,
                        "delta_bw": 0.42,
                        "bc_text": "嗯",
                        "step_ms": 37.5,
                    },
                )
                return

            if path == "/v1/duplex/turn/speak_stream":
                payload = (
                    b": heartbeat\n\n"
                    b"event: message\n"
                    b'data: {"seq": 1, "kind": "token", "text": "\xe5\x97\xaf"}\n\n'
                    b'\n'
                    b'data: {"seq": 2, "kind": "done"}\n\n'
                )
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                self.wfile.flush()
                return

            if path == "/v1/duplex/turn/gen_bc":
                self._send_json(200, {"bc_text": "哦"})
                return

            if path == "/v1/duplex/turn/cancel":
                self._send_json(200, {"cancelled": True})
                return

            if path == "/v1/duplex/turn/boom":
                self._send_json(500, {"error": "boom-body"})
                return

            self._send_json(404, {"error": "unknown route", "path": path})

    return StubHandler


@pytest.fixture()
def stub_server():
    state = StubState()
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(state))
    thread = threading.Thread(target=server.serve_forever, name="kv-bridge-stub", daemon=True)
    thread.start()
    host, port = server.server_address
    base_url = f"http://{host}:{port}"
    try:
        yield base_url, state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture()
def client(stub_server):
    base_url, _state = stub_server
    c = DuplexKVBridgeClient(base_url=base_url, timeout_ms=3000)
    yield c
    c.close()


def test_health_and_profile_get(client):
    health = client.health()
    assert health["ok"] is True
    assert health["model"] == "stub-kv-brain"
    profile = client.profile()
    assert profile["steps"] == 8


def test_reset_and_push_probe_json_post(client, stub_server):
    _base, state = stub_server
    reset = client.reset({"persona_prompt": "you are terse"})
    assert reset["reset"] is True
    assert reset["persona_prompt"] == "you are terse"

    result = client.push_probe(text="今天天气", session_id="s-42", extra={"k": "v"})
    assert result["p_b"] == pytest.approx(0.91)
    assert result["bc_text"] == "嗯"
    assert state.last_push_body["text"] == "今天天气"
    assert state.last_push_body["session_id"] == "s-42"
    assert state.last_push_body["k"] == "v"


def test_speak_stream_parses_sse_ignoring_heartbeat_and_event_lines(client):
    events = list(client.speak_stream({"text": "hi"}))
    assert events == [
        {"seq": 1, "kind": "token", "text": "嗯"},
        {"seq": 2, "kind": "done"},
    ]


def test_404_raises_status_error_with_body(client):
    with pytest.raises(KVBridgeStatusError) as exc_info:
        client._post("/v1/duplex/turn/does-not-exist", {})
    assert exc_info.value.status_code == 404
    assert "unknown route" in exc_info.value.body


def test_500_raises_status_error(client):
    with pytest.raises(KVBridgeStatusError) as exc_info:
        client._post("/v1/duplex/turn/boom", {})
    assert exc_info.value.status_code == 500
    assert "boom-body" in exc_info.value.body
    assert len(exc_info.value.body) <= 300


def test_connection_to_closed_port_raises_unavailable():
    # Reserve and immediately release a port: nothing is listening there.
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    closed_port = sock.getsockname()[1]
    sock.close()

    c = DuplexKVBridgeClient(
        base_url=f"http://127.0.0.1:{closed_port}",
        timeout_ms=800,
        connect_timeout_ms=800,
    )
    try:
        with pytest.raises(KVBridgeUnavailable):
            c.health()
    finally:
        c.close()


def test_context_manager_closes(stub_server):
    base_url, _ = stub_server
    with DuplexKVBridgeClient(base_url=base_url, timeout_ms=1000) as c:
        assert c.health()["ok"] is True
    # close is idempotent
    c.close()
