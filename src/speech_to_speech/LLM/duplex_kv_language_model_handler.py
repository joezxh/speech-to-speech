"""DuplexKit streaming-KV bridge LLM handler (W4, spec A: ``duplex-kv``).

This is a *thin* synchronous adapter between the s2s pipeline queue contract
and the external DuplexKit ``streaming_kv_server`` HTTP+SSE bridge:

* the pipeline engine owns the queue loop — :class:`BaseHandler.run` calls
  :meth:`process` (a generator) for every :class:`GenerateResponseRequest`;
* each turn is mapped onto the bridge conversation contract:

  1. ``POST /v1/duplex/reset`` with a single flattened ``persona_prompt``
     (the bridge reset schema has no ``messages`` array, so system + prior
     turns are flattened into one persona string);
  2. ``POST /v1/duplex/turn/push_probe`` with the latest user text;
  3. ``POST /v1/duplex/turn/speak_stream`` (SSE) whose ``token`` events become
     :class:`LLMResponseChunk` objects and whose terminal ``done`` event ends
     the turn with :class:`EndOfResponse`.

The handler never consumes ``queue_in`` itself and never spawns a thread.
All network access is lazy: constructing the handler does not open a socket,
and tests inject a fake bridge via the ``bridge_client`` setup kwarg or by
assigning ``handler._bridge``.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any, Iterator

from speech_to_speech.LLM.duplex_kv_bridge_client import (
    DuplexKVBridgeClient,
    KVBridgeError,
)
from speech_to_speech.arguments_classes.duplex_kv_language_model_arguments import (
    DuplexKVLanguageModelArguments,
)
from speech_to_speech.baseHandler import BaseHandler
from speech_to_speech.pipeline.messages import (
    EndOfResponse,
    GenerateResponseRequest,
    LLMResponseChunk,
)

logger = logging.getLogger(__name__)

#: Safe server-side generation cap when gen_kwargs does not request one.
DEFAULT_SPEAK_MAX_TOKENS = 180

#: Operator-facing remediation hint appended to every wrapped bridge error.
CHECK_SCRIPT_HINT = "python scripts/check_duplex_kv_env.py --bridge-url {url}"
DEPLOY_DOC_HINT = "docs/streaming-kv-probe-deployment-CN.md"


# ── Pure message/ payload helpers (no network, unit-testable) ───────────────


def _message_text(content: Any) -> str:
    """Return plain text from an OpenAI-style ``content`` value.

    Accepts a plain string, ``None``, or a list of content parts such as
    ``[{"type": "text", "text": "..."}, {"type": "input_text", ...}]``.
    Non-text parts (audio/image) are skipped by this text-only path.
    """

    if content is None:
        return ""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, (list, tuple)):
        pieces: list[str] = []
        for part in content:
            if isinstance(part, str):
                if part.strip():
                    pieces.append(part.strip())
            elif isinstance(part, dict):
                ptype = part.get("type")
                text = part.get("text")
                if isinstance(text, str) and text.strip() and ptype in (None, "text", "input_text", "output_text"):
                    pieces.append(text.strip())
            else:
                text = getattr(part, "text", None)
                if isinstance(text, str) and text.strip():
                    pieces.append(text.strip())
        return "\n".join(pieces).strip()
    text = getattr(content, "text", None)
    return text.strip() if isinstance(text, str) else str(content).strip()


def _last_user_index(messages: list[dict[str, Any]]) -> int | None:
    for idx in range(len(messages) - 1, -1, -1):
        if messages[idx].get("role") == "user":
            return idx
    return None


def extract_latest_user_text(messages: list[dict[str, Any]] | None) -> str:
    """Text of the last ``user`` message in a serialized chat, or ``""``."""

    if not messages:
        return ""
    idx = _last_user_index(messages)
    if idx is None:
        return ""
    return _message_text(messages[idx].get("content"))


def messages_to_persona(
    messages: list[dict[str, Any]] | None,
    instructions: str | None = None,
    *,
    exclude_last_user: bool = True,
) -> str:
    """Flatten system/developer instructions plus prior turns to one persona.

    The streaming-KV bridge reset endpoint only stores a single
    ``persona_prompt`` string, so the multi-turn ``messages`` array is adapted
    to ``System:`` / ``User:`` / ``Assistant:`` / ``Tool:`` lines.  By default
    the final user message is excluded because it is delivered separately via
    ``push_probe``.
    """

    messages = list(messages or [])
    last_user_idx = _last_user_index(messages) if exclude_last_user else None

    system_parts: list[str] = []
    if isinstance(instructions, str) and instructions.strip():
        system_parts.append(instructions.strip())

    for msg in messages:
        role = msg.get("role")
        if role in ("system", "developer"):
            text = _message_text(msg.get("content"))
            if text and text not in system_parts:
                system_parts.append(text)

    lines: list[str] = []
    if system_parts:
        lines.append("\n\n".join(system_parts))

    role_prefix = {"user": "User", "assistant": "Assistant", "tool": "Tool", "function": "Tool"}
    for idx, msg in enumerate(messages):
        role = msg.get("role")
        if role in ("system", "developer"):
            continue
        if last_user_idx is not None and idx == last_user_idx:
            continue
        text = _message_text(msg.get("content"))
        if not text:
            continue
        prefix = role_prefix.get(str(role), str(role or "message").capitalize())
        lines.append(f"{prefix}: {text}")

    return "\n".join(lines).strip()


def build_reset_payload(
    messages: list[dict[str, Any]] | None = None,
    *,
    instructions: str | None = None,
    tools: list[Any] | None = None,
    session_id: str | None = None,
    reset_system_prompt: bool = True,
    step_ms: int | float | None = None,
) -> dict[str, Any]:
    """Build the ``/v1/duplex/reset`` JSON body.

    ``session_id`` is included for tracing/forward-compatibility: the current
    bridge server ignores unknown JSON keys and keeps one duplex brain.
    """

    payload: dict[str, Any] = {}
    if reset_system_prompt:
        payload["persona_prompt"] = messages_to_persona(messages, instructions)
    else:
        payload["persona_prompt"] = None
    if step_ms is not None:
        payload["step_ms"] = step_ms
    if tools:
        payload["tools"] = tools
    if session_id:
        payload["session_id"] = session_id
    return payload


def build_speak_payload(
    *,
    max_tokens: int = DEFAULT_SPEAK_MAX_TOKENS,
    temperature: float | None = None,
    recent_bc: list[str] | None = None,
    prefill_text: str = "",
    prefill_is_complete: bool = False,
) -> dict[str, Any]:
    """Build the ``/v1/duplex/turn/speak_stream`` JSON body with safe defaults."""

    payload: dict[str, Any] = {
        "max_tokens": int(max_tokens),
        "prefill_text": prefill_text or "",
        "prefill_is_complete": bool(prefill_is_complete),
    }
    if temperature is not None:
        payload["temperature"] = float(temperature)
    if recent_bc:
        cleaned = [str(item).strip() for item in recent_bc]
        payload["recent_bc"] = [item for item in cleaned if item]
    return payload


def resolve_session_id(runtime_config: Any, fallback: str) -> str:
    """Prefer the registered realtime trace session id, else a stable uuid."""

    sid = getattr(runtime_config, "trace_session_id", None)
    if sid:
        return str(sid)
    return fallback


def format_bridge_guidance(exc: BaseException, bridge_url: str) -> str:
    """Append actionable remediation to a raw bridge error message."""

    hint = CHECK_SCRIPT_HINT.format(url=bridge_url)
    return (
        f"DuplexKit streaming-KV bridge request failed for {bridge_url}: "
        f"{type(exc).__name__}: {exc}. "
        f"Diagnose with `{hint}` and see {DEPLOY_DOC_HINT}."
    )


def _build_bridge_client(
    bridge_url: str,
    bridge_timeout_ms: int | float,
    request_timeout_s: float,
) -> DuplexKVBridgeClient:
    """Module-level factory hook (tests monkeypatch this or inject ``_bridge``)."""

    return DuplexKVBridgeClient(
        bridge_url,
        bridge_timeout_ms,
        read_timeout_ms=float(request_timeout_s) * 1000.0,
    )


# ── Handler ──────────────────────────────────────────────────────────────────


class DuplexKVLanguageModelHandler(BaseHandler):
    """Queue-contract handler that streams replies from a DuplexKit bridge."""

    def setup(  # type: ignore[override]
        self,
        *,
        model_name: str = DuplexKVLanguageModelArguments.model_name,
        bridge_url: str = DuplexKVLanguageModelArguments.bridge_url,
        bridge_timeout_ms: int = DuplexKVLanguageModelArguments.bridge_timeout_ms,
        request_timeout_s: float = DuplexKVLanguageModelArguments.request_timeout_s,
        profile_name: str = DuplexKVLanguageModelArguments.profile_name,
        n_ctx: int = DuplexKVLanguageModelArguments.n_ctx,
        n_seq_max: int = DuplexKVLanguageModelArguments.n_seq_max,
        session_seq_group: bool = DuplexKVLanguageModelArguments.session_seq_group,
        reset_system_prompt: bool = DuplexKVLanguageModelArguments.reset_system_prompt,
        enable_tools: bool = DuplexKVLanguageModelArguments.enable_tools,
        stream: bool = DuplexKVLanguageModelArguments.stream,
        language: str = DuplexKVLanguageModelArguments.language,
        cancel_scope: Any = None,
        speculative_turns: Any = None,
        gen_kwargs: dict[str, Any] | None = None,
        bridge_client: Any = None,
        **_extra: Any,
    ) -> None:
        # Persist the full resolved config (the registry normalizes the
        # dataclass into plain kwargs; unknown/future keys land in **_extra).
        self.model_name = model_name
        self.bridge_url = str(bridge_url).rstrip("/")
        self.bridge_timeout_ms = bridge_timeout_ms
        self.request_timeout_s = request_timeout_s
        self.profile_name = profile_name
        self.n_ctx = n_ctx
        self.n_seq_max = n_seq_max
        self.session_seq_group = session_seq_group
        self.reset_system_prompt = reset_system_prompt
        self.enable_tools = enable_tools
        self.stream = stream
        self.language = language

        self.cancel_scope = cancel_scope
        self.speculative_turns = speculative_turns
        self.gen_kwargs = dict(gen_kwargs or {})

        # Lazy/injectable bridge handle.
        self._bridge: Any = bridge_client
        self._session_fallback = uuid.uuid4().hex
        self._audio_fallback_used = False

    # ── lifecycle ─────────────────────────────────────────────────────────

    def _get_bridge(self) -> Any:
        if self._bridge is None:
            self._bridge = _build_bridge_client(
                self.bridge_url,
                self.bridge_timeout_ms,
                self.request_timeout_s,
            )
        return self._bridge

    def cleanup(self) -> None:
        bridge = getattr(self, "_bridge", None)
        close = getattr(bridge, "close", None)
        if callable(close):
            try:
                close()
            except Exception:  # noqa: BLE001 - shutdown must not mask errors
                logger.debug("DuplexKV bridge close failed", exc_info=True)

    # ── cancellation helpers ──────────────────────────────────────────────

    def _is_cancelled(self, gen: int | None) -> bool:
        stop_event = getattr(self, "stop_event", None)
        if stop_event is not None and stop_event.is_set():
            return True
        if self.cancel_scope is not None and gen is not None and self.cancel_scope.is_stale(gen):
            return True
        return False

    def _end_of_response(
        self,
        request: GenerateResponseRequest,
        gen: int | None,
        *,
        error: str | None = None,
    ) -> EndOfResponse:
        return EndOfResponse(
            turn_id=request.turn_id,
            turn_revision=request.turn_revision,
            cancel_generation=gen,
            response_key=request.response_key,
            error=error,
        )

    def _cancel_turn(
        self,
        bridge: Any,
        request: GenerateResponseRequest,
        gen: int | None,
        session_id: str,
    ) -> EndOfResponse:
        try:
            bridge.cancel({"session_id": session_id})
        except Exception:  # noqa: BLE001 - cancellation is best-effort
            logger.debug("DuplexKV bridge cancel failed", exc_info=True)
        return self._end_of_response(request, gen)

    # ── request extraction (subclasses may extend) ───────────────────────

    def _serialized_messages(self, request: GenerateResponseRequest) -> list[dict[str, Any]]:
        runtime_config = request.runtime_config
        chat = getattr(runtime_config, "chat", None)
        serializer = getattr(chat, "to_transformers_chat", None)
        if callable(serializer):
            try:
                return list(serializer() or [])
            except Exception:  # noqa: BLE001 - defensive serialization
                logger.debug("chat.to_transformers_chat failed", exc_info=True)
        return []

    def _resolve_instructions(self, request: GenerateResponseRequest) -> str | None:
        runtime_config = request.runtime_config
        response = getattr(request, "response", None)
        instructions = getattr(response, "instructions", None)
        if instructions is None:
            session = getattr(runtime_config, "session", None)
            instructions = getattr(session, "instructions", None)
        return instructions

    def _resolve_tools(self, request: GenerateResponseRequest) -> list[Any] | None:
        if not self.enable_tools:
            return None
        runtime_config = request.runtime_config
        response = getattr(request, "response", None)
        tools = getattr(response, "tools", None)
        if tools is None:
            session = getattr(runtime_config, "session", None)
            tools = getattr(session, "tools", None)
        return tools or None

    def _push_user_input(
        self,
        bridge: Any,
        request: GenerateResponseRequest,
        messages: list[dict[str, Any]],
        user_text: str,
        session_id: str,
    ) -> None:
        """Deliver the latest user turn. Base spec A is text-only."""

        bridge.push_probe(text=user_text or None, session_id=session_id)

    # ── main generator (consumed by BaseHandler._run_loop) ────────────────

    def process(self, input: GenerateResponseRequest) -> Iterator[Any]:  # noqa: A002
        if not isinstance(input, GenerateResponseRequest):
            raise TypeError(f"Unexpected request type: {type(input)!r}")
        request = input

        gen = self.cancel_scope.generation if self.cancel_scope is not None else None
        runtime_config = request.runtime_config
        session_id = resolve_session_id(runtime_config, self._session_fallback)

        messages = self._serialized_messages(request)
        user_text = extract_latest_user_text(messages)
        has_audio = getattr(request, "audio", None) is not None

        # An empty turn (no user text and no PCM) is closed locally without
        # touching the bridge, matching the pipeline's empty-response contract.
        if not user_text and not has_audio:
            yield self._end_of_response(request, gen)
            return

        bridge = self._get_bridge()
        try:
            if self.reset_system_prompt:
                bridge.reset(
                    build_reset_payload(
                        messages,
                        instructions=self._resolve_instructions(request),
                        tools=self._resolve_tools(request),
                        session_id=session_id,
                        reset_system_prompt=True,
                    )
                )

            if self._is_cancelled(gen):
                yield self._cancel_turn(bridge, request, gen, session_id)
                return

            self._push_user_input(bridge, request, messages, user_text, session_id)

            if self._is_cancelled(gen):
                yield self._cancel_turn(bridge, request, gen, session_id)
                return

            yield from self._stream_speak(bridge, request, gen, session_id)
        except KVBridgeError as exc:
            # Do not swallow: BaseHandler turns process() failures into a
            # fail_turn EndOfResponse, and the operator needs the remediation.
            raise KVBridgeError(format_bridge_guidance(exc, self.bridge_url)) from exc

    # ── SSE → pipeline chunks ─────────────────────────────────────────────

    def _speak_payload(self) -> dict[str, Any]:
        return build_speak_payload(
            max_tokens=int(self.gen_kwargs.get("max_tokens", DEFAULT_SPEAK_MAX_TOKENS)),
            temperature=self.gen_kwargs.get("temperature"),
        )

    def _stream_speak(
        self,
        bridge: Any,
        request: GenerateResponseRequest,
        gen: int | None,
        session_id: str,
    ) -> Iterator[Any]:
        language_code = request.language_code or self.language
        for event in bridge.speak_stream(self._speak_payload()):
            if self._is_cancelled(gen):
                yield self._cancel_turn(bridge, request, gen, session_id)
                return
            if not isinstance(event, dict):
                continue
            kind = event.get("event")
            if kind == "token":
                piece = event.get("text")
                if isinstance(piece, str) and piece:
                    yield LLMResponseChunk(
                        text=piece,
                        turn_id=request.turn_id,
                        turn_revision=request.turn_revision,
                        response_key=request.response_key,
                        runtime_config=request.runtime_config,
                        language_code=language_code,
                        selected_language=getattr(request, "selected_language", None),
                        cancel_generation=gen,
                    )
            elif kind == "tool_call":
                # Tool execution is opt-in (enable_tools default false); record
                # the event but keep the text stream contract unchanged.
                logger.info(
                    "DuplexKit bridge tool_call event received (not executed by this backend): %s",
                    {key: event.get(key) for key in ("name", "arguments")},
                )
            elif kind == "error":
                raise KVBridgeError(f"bridge speak_stream error event: {event}")
            elif kind == "done":
                break
            else:
                logger.debug("DuplexKit bridge unhandled SSE event: %s", kind)

        yield self._end_of_response(request, gen)


__all__ = [
    "DuplexKVLanguageModelHandler",
    "build_reset_payload",
    "build_speak_payload",
    "extract_latest_user_text",
    "format_bridge_guidance",
    "messages_to_persona",
    "resolve_session_id",
]
