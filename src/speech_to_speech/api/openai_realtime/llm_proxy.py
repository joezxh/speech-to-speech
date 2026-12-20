"""LLM proxy: OpenAI-compatible passthrough for remote LLM backends.

Mounts ``POST /v1/chat/completions`` (backend ``chat-completions``) or
``POST /v1/responses`` (backend ``responses-api``) as a passthrough to the
configured upstream provider. The server performs no authentication and no
throttling of its own: it is designed to run on a trusted network or behind
a gateway that owns access control (the s2s-endpoint compute replica gates
these paths with the session's HF token). Requests never touch pipeline
units' queues or cancel scopes, so proxied generations run fully concurrent
with the speech pipeline and are never interrupted by new speech.
"""

import json
import logging
import re
from collections.abc import AsyncIterator, Collection
from typing import Any
from urllib.parse import urlparse

import httpx2
from fastapi import FastAPI, Request, Response
from pydantic import BaseModel
from starlette.background import BackgroundTask
from starlette.responses import StreamingResponse

from speech_to_speech.api.openai_realtime.openapi_meta import openai_error_response
from speech_to_speech.pipeline.kv_probe_observability import emit_kv_probe

logger = logging.getLogger(__name__)

DEFAULT_UPSTREAM_BASE_URL = "https://api.openai.com/v1"

# Route-B streaming KV correlation headers (plan D3 / W5). The request header
# is always attached (possibly empty); unknown headers are ignored by any
# OpenAI-compatible upstream. LCP observation headers from the bridge/upstream
# use the ``x-s2s-lcp-`` prefix.
PREFIX_ID_REQUEST_HEADER = "x-s2s-prefix-id"
LCP_RESPONSE_HEADER_PREFIX = "x-s2s-lcp-"
SESSION_ID_REQUEST_HEADER = "x-s2s-session-id"
_PATHS = {
    "chat-completions": "/v1/chat/completions",
    "responses-api": "/v1/responses",
}


class LLMProxyConfig(BaseModel):
    enabled: bool = False
    llm_backend: str | None = None
    upstream_base_url: str | None = None
    upstream_api_key: str | None = None
    model_name: str | None = None
    connect_timeout_s: float = 10.0
    # Route-B KV experiments (plan D3/W5): suffix-only wire mode is strictly
    # opt-in and additionally gated by an explicit upstream-host allowlist.
    # Default deployment keeps the full messages/input body byte-identical.
    kv_lcp_suffix_only: bool = False
    kv_lcp_allowed_hosts: list[str] = []


class LLMProxyUsage(BaseModel):
    """Replica-local proxy counters, reset with the process.

    Surfaced as the additive ``llm_proxy`` section of the usage endpoint.
    429 is its own bucket (not double-counted under 4xx) so a melting
    client is visible at a glance.
    """

    requests: int = 0
    responses_2xx: int = 0
    responses_4xx: int = 0
    responses_429: int = 0
    responses_5xx: int = 0
    input_tokens: int = 0
    output_tokens: int = 0

    def record_status(self, status: int) -> None:
        self.requests += 1
        if status == 429:
            self.responses_429 += 1
        elif 200 <= status < 300:
            self.responses_2xx += 1
        elif 400 <= status < 500:
            self.responses_4xx += 1
        elif status >= 500:
            self.responses_5xx += 1

    def record_token_payload(self, payload: Any) -> None:
        """Accumulate tokens from any upstream JSON payload that carries usage.

        Handles the three shapes the proxy sees: chat completions bodies and
        stream chunks (``usage`` at the top level, prompt/completion keys),
        Responses bodies (``usage`` at the top level, input/output keys), and
        Responses streaming events (``usage`` under ``response``).
        """
        if not isinstance(payload, dict):
            return
        usage = payload.get("usage")
        if not isinstance(usage, dict):
            response = payload.get("response")
            usage = response.get("usage") if isinstance(response, dict) else None
        if not isinstance(usage, dict):
            return
        input_tokens = usage.get("input_tokens", usage.get("prompt_tokens"))
        output_tokens = usage.get("output_tokens", usage.get("completion_tokens"))
        if isinstance(input_tokens, int):
            self.input_tokens += input_tokens
        if isinstance(output_tokens, int):
            self.output_tokens += output_tokens

    def record_sse_event(self, event: bytes) -> None:
        for line in event.splitlines():
            if not line.startswith(b"data:"):
                continue
            data = line[len(b"data:") :].strip()
            if not data or data == b"[DONE]":
                continue
            try:
                payload = json.loads(data)
            except ValueError:
                continue
            self.record_token_payload(payload)


class _ErrorDetail(BaseModel):
    message: str
    type: str


class _ErrorEnvelope(BaseModel):
    error: _ErrorDetail


def _error_response(status_code: int, message: str, error_type: str) -> Response:
    envelope = _ErrorEnvelope(error=_ErrorDetail(message=message, type=error_type))
    return Response(
        content=envelope.model_dump_json(),
        status_code=status_code,
        media_type="application/json",
    )


def _verbatim_response(upstream: httpx2.Response, content: bytes) -> Response:
    return Response(
        content=content,
        status_code=upstream.status_code,
        media_type=upstream.headers.get("content-type"),
    )


def _upstream_unreachable(error: httpx2.HTTPError) -> Response:
    logger.warning(f"LLM proxy: upstream request failed: {type(error).__name__}: {error}")
    return _error_response(502, f"Upstream request failed: {type(error).__name__}", "upstream_unreachable")


# ── Streaming KV / LCP observation helpers (W5, additive & default-safe) ────


def _extract_prefix_id(request: Request, body: dict[str, Any]) -> str:
    """Resolve the ``x-s2s-prefix-id`` correlation value for an outbound call.

    Precedence: inbound request header → ``metadata.x_s2s_prefix_id`` /
    ``metadata.x-s2s-prefix-id`` in the JSON body (Chat Completions and
    Responses both allow a free-form ``metadata`` object) → ``""``. The value
    is always a string so the outbound header is safely attachable.
    """
    inbound = request.headers.get(PREFIX_ID_REQUEST_HEADER)
    if inbound:
        return str(inbound)
    metadata = body.get("metadata")
    if isinstance(metadata, dict):
        value = metadata.get("x_s2s_prefix_id")
        if value is None:
            value = metadata.get(PREFIX_ID_REQUEST_HEADER)
        if value:
            return str(value)
    return ""


def _observe_lcp_response_headers(
    upstream_headers: Any,
    *,
    prefix_id: str,
    session_id: str | None,
) -> dict[str, str] | None:
    """Log + machine-emit any ``x-s2s-lcp-*`` upstream response headers.

    Observation only: the client response is never modified. Returns the
    collected header mapping (``{}`` when none) so callers/tests can assert.
    """
    try:
        lcp_headers = {
            str(key): str(value)
            for key, value in upstream_headers.items()
            if str(key).lower().startswith(LCP_RESPONSE_HEADER_PREFIX)
        }
    except Exception:  # noqa: BLE001 - header inspection must never break proxying
        logger.debug("failed to inspect upstream LCP headers", exc_info=True)
        return None
    if not lcp_headers:
        return lcp_headers
    logger.debug(
        "Upstream LCP headers for prefix_id=%r session=%r: %s",
        prefix_id,
        session_id,
        lcp_headers,
    )
    try:
        emit_kv_probe(
            {
                "type": "kv_probe",
                "event_type": "lcp_headers",
                "session_id": session_id,
                "prefix_id": prefix_id or None,
                "lcp_headers": lcp_headers,
            }
        )
    except Exception:  # noqa: BLE001 - observability is best-effort
        logger.debug("failed to emit LCP header observation", exc_info=True)
    return lcp_headers


def _apply_lcp_suffix_only(
    body: dict[str, Any],
    *,
    enabled: bool = False,
    allowed_hosts: Collection[str] = (),
    upstream_url: str = "",
) -> dict[str, Any]:
    """Reserved Route-B experimental "suffix-only" body transform (plan D3/W5).

    The wire mode may activate only when **both** gates pass:

    1. ``kv_lcp_suffix_only`` is explicitly enabled in the KV probe / proxy
       configuration (it defaults to ``False``), and
    2. the parsed upstream host of ``upstream_url`` is present in the
       explicit ``kv_lcp_allowed_hosts`` allowlist.

    This build ships the gated seam without the token-level transform: when
    disabled (the default), when the host is not allowlisted, or when the
    transform is not yet implemented, *body is returned unchanged* and the
    complete ``messages`` / ``input`` payload is forwarded, preserving OpenAI
    protocol semantics. The future implementation must only strip a prefix
    for a warm LCP session and must never alter message roles/order or send a
    suffix to a cold session.
    """
    if not enabled:
        return body
    host = (urlparse(upstream_url).hostname or "").lower()
    allowed = {str(h).strip().lower() for h in allowed_hosts if str(h).strip()}
    if host not in allowed:
        logger.debug(
            "kv_lcp_suffix_only enabled but upstream host %r is not in kv_lcp_allowed_hosts; body unchanged",
            host,
        )
        return body
    # TODO(duplex-kv W5+): consult the per-session LcpSessionState and replace
    # the already-cached prefix with its token suffix (text_sync semantics).
    logger.debug(
        "kv_lcp_suffix_only gate passed for host %r, but the suffix transform is not implemented in this build; body unchanged",
        host,
    )
    return body


def mount_llm_proxy(app: FastAPI, config: LLMProxyConfig | None) -> LLMProxyUsage:
    """Mount the proxy paths on *app* according to *config*.

    Both known paths always answer: the path matching an enabled remote
    backend proxies, every other combination answers 501 naming the reason,
    so a misconfigured deployment is diagnosed in one request.

    Returns the usage counters the passthrough records into, for the usage
    endpoint to surface (all zeros when the proxy is unavailable).
    """
    config = config or LLMProxyConfig()
    usage = LLMProxyUsage()

    if not config.enabled:
        reason = "The LLM proxy is disabled. Start the server with --enable_llm_proxy to enable it."
    elif config.llm_backend not in _PATHS:
        reason = (
            f"The LLM proxy requires a remote LLM backend; this server runs '{config.llm_backend}'. "
            "It works with --llm_backend chat-completions or --llm_backend responses-api."
        )
    else:
        reason = None

    if reason is not None:
        for path in _PATHS.values():
            _mount_unavailable(app, path, reason)
        return usage

    assert config.llm_backend is not None
    serving_path = _PATHS[config.llm_backend]
    for path in _PATHS.values():
        if path == serving_path:
            _mount_passthrough(app, path, config, usage)
        else:
            _mount_unavailable(
                app,
                path,
                f"This server runs the '{config.llm_backend}' backend; use {serving_path} instead.",
            )
    return usage


def _mount_unavailable(app: FastAPI, path: str, reason: str) -> None:
    @app.post(
        path,
        summary=f"LLM 补全接口（{path}，当前后端不可用）",
        description=(
            f"OpenAI 兼容的 LLM 补全接口 **{path}**。\n\n"
            f"当前服务运行的后端不提供该接口形态，因此调用会得到 501 与明确原因：\n\n"
            f"> {reason}\n\n"
            "请改用服务端实际支持的路径（见响应体的 `error.message`）。\n\n"
            "```bash\ncurl -X POST http://localhost:8765%s \\\n"
            "  -H \"Content-Type: application/json\" \\\n"
            "  -d '{\"model\":\"qwen3.5-2b\",\"messages\":[{\"role\":\"user\",\"content\":\"你好\"}]}'\n```" % path
        ),
        tags=["LLM 代理"],
        response_description="错误说明",
        responses={
            501: {
                "description": "该后端形态未启用。",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "error": {
                                    "type": "object",
                                    "properties": {
                                        "message": {"type": "string"},
                                        "type": {"type": "string", "example": "not_implemented"},
                                    },
                                }
                            },
                        },
                        "example": {"error": {"message": reason, "type": "not_implemented"}},
                    }
                },
            }
        },
    )
    async def unavailable_endpoint() -> Response:
        return _error_response(501, reason, "not_implemented")


def _mount_passthrough(
    app: FastAPI,
    path: str,
    config: LLMProxyConfig,
    usage: LLMProxyUsage,
) -> None:
    base_url = (config.upstream_base_url or DEFAULT_UPSTREAM_BASE_URL).rstrip("/")
    upstream_url = base_url + path.removeprefix("/v1")

    @app.post(
        path,
        summary=f"LLM 补全接口（{path}）",
        description=(
            f"OpenAI 兼容的 LLM 补全接口 **{path}**，转发到上游 LLM 服务"
            f"（`{base_url}`）。\n\n"
            "* 请求体与 OpenAI Chat Completions / Responses API 一致，"
            "服务端会覆盖 `model` 为配置的模型；Responses 形态强制 `store=false`。\n"
            "* `stream=true` 时上游帧逐条透传（含最终 usage 帧）。\n"
            "* 上游错误按原状态码透传；请求体不是合法 JSON 对象返回 400。\n\n"
            "```bash\ncurl -X POST http://localhost:8765%s \\\n"
            "  -H \"Content-Type: application/json\" \\\n"
            "  -d '{\"model\":\"qwen3.5-2b\",\"messages\":[{\"role\":\"user\",\"content\":\"用一句话介绍你自己\"}],\"stream\":false}'\n```" % path
        ),
        tags=["LLM 代理"],
        response_description="上游响应（原样透传）",
        responses={
            200: {
                "description": "上游响应（原样透传）。",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "id": {"type": "string", "example": "chatcmpl-abc123"},
                                "model": {"type": "string", "example": "qwen3.5-2b"},
                                "choices": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "message": {
                                                "type": "object",
                                                "properties": {
                                                    "role": {"type": "string", "example": "assistant"},
                                                    "content": {"type": "string", "example": "你好，我是一个语音助手。"},
                                                },
                                            }
                                        },
                                    },
                                },
                                "usage": {
                                    "type": "object",
                                    "properties": {
                                        "prompt_tokens": {"type": "integer", "example": 16},
                                        "completion_tokens": {"type": "integer", "example": 4},
                                        "total_tokens": {"type": "integer", "example": 20},
                                    },
                                },
                            },
                        },
                    }
                },
            },
            400: openai_error_response("请求体不是合法 JSON 对象。", "invalid_request_error"),
            502: openai_error_response("上游返回异常。", "upstream_unreachable"),
            504: openai_error_response("上游超时。", "upstream_timeout"),
        },
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "model": {
                                    "type": "string",
                                    "description": "模型名；服务端会覆盖为配置的模型。",
                                    "example": "qwen3.5-2b",
                                },
                                "messages": {
                                    "type": "array",
                                    "description": "对话消息列表。",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "role": {"type": "string", "example": "user"},
                                            "content": {"type": "string", "example": "用一句话介绍你自己"},
                                        },
                                    },
                                },
                                "stream": {
                                    "type": "boolean",
                                    "description": "是否流式返回。",
                                    "example": False,
                                },
                                "temperature": {"type": "number", "example": 0.7},
                            },
                            "required": ["messages"],
                        },
                        "example": {
                            "model": "qwen3.5-2b",
                            "messages": [{"role": "user", "content": "用一句话介绍你自己"}],
                            "stream": False,
                        },
                    }
                },
            }
        },
    )
    async def passthrough_endpoint(request: Request) -> Response:
        response = await _proxy(request)
        usage.record_status(response.status_code)
        return response

    async def _proxy(request: Request) -> Response:
        try:
            body = await request.json()
        except Exception:
            return _error_response(400, "Request body must be valid JSON.", "invalid_request_error")
        if not isinstance(body, dict):
            # Valid JSON is not necessarily an object; anything else cannot
            # carry the mutations below and would be rejected upstream anyway.
            return _error_response(400, "Request body must be a JSON object.", "invalid_request_error")
        body["model"] = config.model_name
        if path == _PATHS["responses-api"]:
            # Session holders are anonymous; forcing store off keeps them from
            # creating persistent state on the operator's provider account.
            body["store"] = False
        elif body.get("stream"):
            # Streamed chat completions only report usage when asked; inject
            # the ask so the proxy can account tokens. The client receives
            # every upstream frame verbatim, including the final usage chunk
            # it may not have requested (valid protocol). Responses streams
            # always carry usage on response.completed, so no mutation there.
            # A non-dict stream_options is left alone for the upstream to
            # reject with its own error.
            stream_options = body.get("stream_options")
            if stream_options is None or isinstance(stream_options, dict):
                body["stream_options"] = {**(stream_options or {}), "include_usage": True}

        # Reserved Route-B suffix-only experiment. Default config leaves this
        # branch skipped entirely, so the forwarded body stays identical.
        if getattr(config, "kv_lcp_suffix_only", False):
            body = _apply_lcp_suffix_only(
                body,
                enabled=True,
                allowed_hosts=getattr(config, "kv_lcp_allowed_hosts", ()) or (),
                upstream_url=upstream_url,
            )

        # Additive correlation header: inbound/metadata prefix id or "".
        # Unknown headers are ignored by stock OpenAI-compatible upstreams.
        prefix_id = _extract_prefix_id(request, body)
        session_id = request.headers.get(SESSION_ID_REQUEST_HEADER)
        headers = {
            "Authorization": f"Bearer {config.upstream_api_key}",
            PREFIX_ID_REQUEST_HEADER: prefix_id,
        }
        # Generation can legitimately take minutes, so only the connect
        # phase gets a timeout; reads (streamed or not) have none.
        timeout = httpx2.Timeout(None, connect=config.connect_timeout_s)

        if not body.get("stream"):
            try:
                async with httpx2.AsyncClient(timeout=timeout) as client:
                    upstream = await client.post(upstream_url, json=body, headers=headers)
            except httpx2.HTTPError as e:
                return _upstream_unreachable(e)
            if upstream.status_code < 400:
                try:
                    usage.record_token_payload(upstream.json())
                except ValueError:
                    pass
            _observe_lcp_response_headers(
                upstream.headers, prefix_id=prefix_id, session_id=session_id
            )
            return _verbatim_response(upstream, upstream.content)

        # Streaming: forward every upstream byte as it arrives. The client
        # and upstream response stay open for the response's lifetime and are
        # closed by the background task after the last byte is sent.
        client = httpx2.AsyncClient(timeout=timeout)
        try:
            upstream_request = client.build_request("POST", upstream_url, json=body, headers=headers)
            upstream = await client.send(upstream_request, stream=True)
        except httpx2.HTTPError as e:
            await client.aclose()
            return _upstream_unreachable(e)
        except Exception:
            await client.aclose()
            raise

        # Response headers are available as soon as send() returns; observe
        # them before the error-status buffering branch as well.
        _observe_lcp_response_headers(
            upstream.headers, prefix_id=prefix_id, session_id=session_id
        )

        async def _cleanup() -> None:
            await upstream.aclose()
            await client.aclose()

        if upstream.status_code >= 400:
            # Error before any frame: pass status and body through verbatim,
            # buffered, exactly as a non-streaming answer would be.
            content = await upstream.aread()
            await _cleanup()
            return _verbatim_response(upstream, content)

        async def _stream_and_cleanup() -> AsyncIterator[bytes]:
            # The generator owns the cleanup: Starlette only runs background
            # tasks after a successful send, so an upstream failure or a
            # client disconnect mid-stream would otherwise leak the httpx2
            # client and its connection. The finally runs on normal
            # exhaustion, on upstream errors, and on cancellation alike; the
            # BackgroundTask below is a harmless second aclose for the
            # successful path.
            try:
                async for chunk in _forward_and_account(upstream, usage):
                    yield chunk
            finally:
                await _cleanup()

        return StreamingResponse(
            _stream_and_cleanup(),
            status_code=upstream.status_code,
            media_type=upstream.headers.get("content-type"),
            background=BackgroundTask(_cleanup),
        )


# SSE events end at a blank line; the spec allows LF, CRLF, or CR line endings.
_SSE_EVENT_END = re.compile(rb"\r\n\r\n|\n\n|\r\r")


async def _forward_and_account(upstream: httpx2.Response, usage: LLMProxyUsage) -> AsyncIterator[bytes]:
    """Yield upstream bytes while parsing SSE events for token usage.

    ``aiter_bytes`` (not ``aiter_raw``): the upstream may compress the
    stream, and the forwarded response carries no Content-Encoding header,
    so the bytes must be decoded here — for the client and for the SSE
    accounting alike. An uncompressed stream passes through byte-identical.
    Accounting happens on a copy of the stream; nothing it does can change
    what the client receives.
    """
    buffer = b""
    async for chunk in upstream.aiter_bytes():
        yield chunk
        buffer += chunk
        while True:
            end = _SSE_EVENT_END.search(buffer)
            if end is None:
                break
            event, buffer = buffer[: end.start()], buffer[end.end() :]
            usage.record_sse_event(event)
