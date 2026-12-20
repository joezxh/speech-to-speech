"""Synchronous HTTP/SSE client for the DuplexKit streaming-KV brain server (W2).

Routes and JSON field names are aligned 1:1 with
``duplex_kit/llm/streaming_kv_server.py`` (``_StreamingKVHandler.do_GET/do_POST``):

* ``GET  /health``
* ``GET  /v1/duplex/profile``
* ``POST /v1/duplex/reset``
* ``POST /v1/duplex/turn/push_probe``        -> ``{probed, p_w, p_b, p_s, p_i, ...}``
* ``POST /v1/duplex/turn/gen_bc``
* ``POST /v1/duplex/turn/prefetch_first_clause``
* ``POST /v1/duplex/turn/cancel``
* ``POST /v1/duplex/turn/sync_interrupt``
* ``POST /v1/duplex/turn/speak_stream``          (SSE ``data: {json}\\n\\n``)
* ``POST /v1/duplex/turn/tool_result_stream``    (SSE)
* ``POST /v1/duplex/overlap/begin``
* ``POST /v1/duplex/overlap/push_probe``
* ``POST /v1/duplex/overlap/steer_stream``       (SSE)
* ``POST /v1/duplex/overlap/end``

The client is dependency-light (``httpx`` only), accepts an injectable
``transport``/``client`` for tests, and maps connection/timeout failures to
:class:`KVBridgeUnavailable` and HTTP error statuses to
:class:`KVBridgeStatusError`.
"""

from __future__ import annotations

import base64
import json
import logging
from collections.abc import Iterator
from typing import Any
from urllib.parse import urlparse

import httpx

__all__ = [
    "KVBridgeError",
    "KVBridgeUnavailable",
    "KVBridgeStatusError",
    "DuplexKVBridgeClient",
]

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "http://127.0.0.1:8080"
DEFAULT_TIMEOUT_MS = 1500


class KVBridgeError(Exception):
    """Base class for all bridge client errors."""


class KVBridgeUnavailable(KVBridgeError):
    """The bridge could not be reached (connection refused, DNS, timeout)."""


class KVBridgeStatusError(KVBridgeError):
    """The bridge answered with an HTTP error status (>=400)."""

    def __init__(self, status_code: int, body: str = "", path: str = "") -> None:
        self.status_code = int(status_code)
        # Keep only a short, log-safe slice of the upstream response body.
        self.body = (body or "")[:300]
        self.path = path
        super().__init__(f"KV bridge {path or '<request>'} returned HTTP {self.status_code}: {self.body}")


def _b64_pcm(pcm_f32_b64: str | bytes | None) -> str | None:
    if pcm_f32_b64 is None:
        return None
    if isinstance(pcm_f32_b64, bytes):
        return base64.b64encode(pcm_f32_b64).decode("ascii")
    return str(pcm_f32_b64)


class DuplexKVBridgeClient:
    """Thin synchronous wrapper around the DuplexKit streaming-KV HTTP API."""

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        timeout_ms: int | float = DEFAULT_TIMEOUT_MS,
        *,
        connect_timeout_ms: int | float | None = None,
        read_timeout_ms: int | float | None = None,
        transport: httpx.BaseTransport | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        total_s = float(timeout_ms) / 1000.0
        timeout = httpx.Timeout(
            total_s,
            connect=float(connect_timeout_ms if connect_timeout_ms is not None else timeout_ms) / 1000.0,
            read=float(read_timeout_ms if read_timeout_ms is not None else timeout_ms) / 1000.0,
        )
        # The default bridge is loopback: corporate/system proxies (including
        # Windows registry proxies picked up via trust_env) must never intercept
        # 127.0.0.1 traffic, otherwise a refused local port surfaces as 502.
        parsed_host = (urlparse(self.base_url).hostname or "").lower().strip("[]")
        loopback_hosts = {"127.0.0.1", "localhost", "::1"}
        trust_env = parsed_host not in loopback_hosts
        self._client = client or httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            transport=transport,
            headers={"accept": "application/json"},
            trust_env=trust_env,
        )
        self._owns_client = client is None

    # ── lifecycle ────────────────────────────────────────────────────────

    def close(self) -> None:
        if self._owns_client:
            try:
                self._client.close()
            except Exception:  # noqa: BLE001 - close must not mask shutdown
                logger.debug("KV bridge client close failed", exc_info=True)

    def __enter__(self) -> "DuplexKVBridgeClient":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    # ── core helpers ─────────────────────────────────────────────────────

    def _request_json(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            response = self._client.request(method, path, json=payload)
        except httpx.HTTPStatusError as exc:  # defensive; we do not raise_for_status
            raise KVBridgeStatusError(exc.response.status_code, exc.response.text, path) from exc
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise KVBridgeUnavailable(f"KV bridge {path} unavailable: {type(exc).__name__}: {exc}") from exc

        if response.status_code >= 400:
            raise KVBridgeStatusError(response.status_code, response.text, path)
        if not response.content:
            return {}
        try:
            data = response.json()
        except (json.JSONDecodeError, ValueError) as exc:
            raise KVBridgeError(f"KV bridge {path} returned non-JSON body: {response.text[:200]}") from exc
        if not isinstance(data, dict):
            return {"data": data}
        return data

    def _post(self, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._request_json("POST", path, payload if payload is not None else {})

    def _get(self, path: str) -> dict[str, Any]:
        return self._request_json("GET", path)

    def _post_sse(self, path: str, payload: dict[str, Any] | None = None) -> Iterator[dict[str, Any]]:
        """POST and parse an SSE response (`data: {json}` frames).

        Blank lines, ``:`` comments/heartbeats and ``event:`` lines are
        ignored. A terminal ``data: [DONE]`` stops iteration.
        """
        try:
            stream_cm = self._client.stream("POST", path, json=payload if payload is not None else {})
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise KVBridgeUnavailable(f"KV bridge {path} unavailable: {type(exc).__name__}: {exc}") from exc

        with stream_cm as response:
            if response.status_code >= 400:
                body = response.read().decode("utf-8", errors="replace")
                raise KVBridgeStatusError(response.status_code, body, path)
            try:
                for raw_line in response.iter_lines():
                    if not raw_line:
                        continue
                    line = raw_line.strip()
                    if not line or line.startswith(":") or line.startswith("event:"):
                        continue
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].lstrip()
                    if data == "[DONE]":
                        break
                    if not data:
                        continue
                    try:
                        event = json.loads(data)
                    except json.JSONDecodeError:
                        logger.debug("Ignoring non-JSON SSE data frame: %r", data[:120])
                        continue
                    if isinstance(event, dict):
                        yield event
                    else:
                        yield {"data": event}
            except KVBridgeError:
                raise
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                raise KVBridgeUnavailable(f"KV bridge SSE {path} interrupted: {type(exc).__name__}: {exc}") from exc

    # ── system / session ────────────────────────────────────────────────

    def health(self) -> dict[str, Any]:
        return self._get("/health")

    def profile(self) -> dict[str, Any]:
        return self._get("/v1/duplex/profile")

    def reset(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """Reset the duplex session. Payload may set persona_prompt/step_ms/tools."""
        return self._post("/v1/duplex/reset", payload)

    # ── turn probing / decisions ─────────────────────────────────────────

    def push_probe(
        self,
        text: str | None = None,
        pcm_f32_b64: str | bytes | None = None,
        session_id: str | None = None,
        extra: dict[str, Any] | None = None,
        *,
        generate_bc: bool | None = None,
    ) -> dict[str, Any]:
        """Push the latest text/audio hypothesis and return W/B/S/I probabilities.

        ``session_id`` is forwarded for tracing/forward-compatibility; the
        current bridge server keeps a single duplex brain and ignores unknown
        JSON keys.
        """
        body: dict[str, Any] = {}
        if text is not None:
            body["text"] = text
        encoded_pcm = _b64_pcm(pcm_f32_b64)
        if encoded_pcm is not None:
            body["pcm_f32_b64"] = encoded_pcm
        if session_id is not None:
            body["session_id"] = session_id
        if generate_bc is not None:
            body["generate_bc"] = bool(generate_bc)
        if extra:
            body.update(extra)
        return self._post("/v1/duplex/turn/push_probe", body)

    def gen_backchannel(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """Generate a one-word backchannel; payload may contain ``avoid_words``."""
        return self._post("/v1/duplex/turn/gen_bc", payload)

    def prefetch_first_clause(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._post("/v1/duplex/turn/prefetch_first_clause", payload)

    def cancel(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._post("/v1/duplex/turn/cancel", payload)

    def sync_interrupt(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._post("/v1/duplex/turn/sync_interrupt", payload or {})

    def speak_stream(self, payload: dict[str, Any]) -> Iterator[dict[str, Any]]:
        """SSE: stream the spoken response for the current turn."""
        yield from self._post_sse("/v1/duplex/turn/speak_stream", payload)

    def tool_result_stream(self, payload: dict[str, Any]) -> Iterator[dict[str, Any]]:
        """SSE: stream the answer following a tool result."""
        yield from self._post_sse("/v1/duplex/turn/tool_result_stream", payload)

    # ── overlap speech ───────────────────────────────────────────────────

    def overlap_begin(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._post("/v1/duplex/overlap/begin", payload)

    def overlap_push_probe(
        self,
        text: str | None = None,
        pcm_f32_b64: str | bytes | None = None,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {}
        if text is not None:
            body["text"] = text
        encoded_pcm = _b64_pcm(pcm_f32_b64)
        if encoded_pcm is not None:
            body["pcm_f32_b64"] = encoded_pcm
        if extra:
            body.update(extra)
        return self._post("/v1/duplex/overlap/push_probe", body)

    # Alias matching the task's ``push_probe`` naming for the overlap route.
    push_overlap_probe = overlap_push_probe

    def overlap_steer_stream(self, payload: dict[str, Any] | None = None) -> Iterator[dict[str, Any]]:
        yield from self._post_sse("/v1/duplex/overlap/steer_stream", payload)

    def overlap_end(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._post("/v1/duplex/overlap/end", payload)
