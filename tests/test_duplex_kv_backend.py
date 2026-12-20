"""Unit tests for the ``duplex-kv`` LLM backend (W4 spec A).

No GPU, no real DuplexKit server and no HfArgumentParser: the HTTP/SSE bridge
is replaced by an in-process :class:`FakeBridge`, handlers are constructed
directly (or through the real registry factory with a lightweight
:class:`HandlerContext`), and ``process()`` generators are drained inline.

Run:
    set PYTHONPATH=src
    .venv\\Scripts\\python.exe -m pytest tests/test_duplex_kv_backend.py -q
"""

from __future__ import annotations

import queue
import threading
from dataclasses import fields
from types import SimpleNamespace

import pytest

from speech_to_speech.LLM.duplex_kv_bridge_client import (
    KVBridgeError,
    KVBridgeUnavailable,
)
from speech_to_speech.LLM.duplex_kv_language_model_handler import (
    DuplexKVLanguageModelHandler,
    build_reset_payload,
    build_speak_payload,
    extract_latest_user_text,
    messages_to_persona,
    resolve_session_id,
)
from speech_to_speech.arguments_classes.duplex_kv_language_model_arguments import (
    DuplexKVLanguageModelArguments,
)
from speech_to_speech.arguments_classes.module_arguments import ModuleArguments
from speech_to_speech.backend_registry import LLM_BACKENDS, HandlerContext
from speech_to_speech.LLM.chat import Chat, make_user_message
from speech_to_speech.api.openai_realtime.runtime_config import RuntimeConfig
from speech_to_speech.pipeline.cancel_scope import CancelScope
from speech_to_speech.pipeline.messages import (
    EndOfResponse,
    GenerateResponseRequest,
    LLMResponseChunk,
)
from openai.types.realtime.realtime_session_create_request import RealtimeSessionCreateRequest


# ── Fakes / builders ────────────────────────────────────────────────────────


class FakeBridge:
    """Records every bridge call and replays preset SSE-style events."""

    def __init__(self, events=None):
        self.events = events if events is not None else [
            {"event": "token", "text": "Hallo "},
            {"event": "token", "text": "Welt"},
            {"event": "done", "text": "Hallo Welt", "tool_calls": []},
        ]
        self.reset_calls: list = []
        self.probe_calls: list = []
        self.speak_calls: list = []
        self.cancel_calls: list = []
        self.closed = False
        self.reset_error: BaseException | None = None
        self.speak_error: BaseException | None = None
        self.on_speak = None

    def reset(self, payload=None):
        self.reset_calls.append(payload)
        if self.reset_error is not None:
            raise self.reset_error
        return {"ok": True}

    def push_probe(self, text=None, pcm_f32_b64=None, session_id=None, extra=None, generate_bc=None):
        self.probe_calls.append(
            {"text": text, "pcm": pcm_f32_b64, "session_id": session_id}
        )
        return {"probed": True}

    def speak_stream(self, payload):
        self.speak_calls.append(payload)
        if self.on_speak is not None:
            self.on_speak(self)
        if self.speak_error is not None:
            raise self.speak_error
        for event in self.events:
            yield event

    def cancel(self, payload=None):
        self.cancel_calls.append(payload)
        return {"cancelled": True}

    def close(self):
        self.closed = True


def _runtime_config(chat=None, instructions="Du bist ein Roboter."):
    return RuntimeConfig(
        chat=chat or Chat(10),
        session=RealtimeSessionCreateRequest(type="realtime", instructions=instructions),
    )


def make_request(text="Hallo", *, audio=None, audio_sample_rate=16000, chat=None):
    if chat is None:
        chat = Chat(10)
        if text is not None:
            chat.add_item(make_user_message(text))
    return GenerateResponseRequest(
        runtime_config=_runtime_config(chat),
        language_code="de",
        turn_id="turn-1",
        turn_revision=0,
        audio=audio,
        audio_sample_rate=audio_sample_rate,
    )


def make_handler(fake=None, *, cancel_scope=None, stop_event=None, bridge_client=True, **setup):
    kwargs = dict(
        bridge_url="http://bridge.test:8080",
        reset_system_prompt=True,
        enable_tools=False,
    )
    kwargs.update(setup)
    if cancel_scope is not None:
        kwargs["cancel_scope"] = cancel_scope
    if bridge_client:
        kwargs["bridge_client"] = fake if fake is not None else FakeBridge()
    handler = DuplexKVLanguageModelHandler(
        stop_event or threading.Event(),
        queue.Queue(),
        queue.Queue(),
        setup_kwargs=kwargs,
    )
    if fake is not None and not bridge_client:
        handler._bridge = fake
    return handler


# ── Registry / wiring ────────────────────────────────────────────────────────


def test_registry_exposes_duplex_kv_with_text_only_capability():
    spec = LLM_BACKENDS["duplex-kv"]
    assert spec.name == "duplex-kv"
    assert spec.kind == "llm"
    assert spec.config_type is DuplexKVLanguageModelArguments
    assert spec.models == ()
    assert spec.capabilities.supports_audio_input is False
    assert spec.capabilities.supports_llm_proxy is False
    assert callable(spec.create_handler)

    choices = {f.name: f for f in fields(ModuleArguments)}["llm_backend"].metadata["choices"]
    assert "duplex-kv" in choices
    assert tuple(LLM_BACKENDS) == tuple(choices)


def test_registry_factory_constructs_handler_from_normalized_config():
    spec = LLM_BACKENDS["duplex-kv"]
    config = spec.normalize(DuplexKVLanguageModelArguments())
    ctx = HandlerContext(
        stop_event=threading.Event(),
        queue_in=queue.Queue(),
        queue_out=queue.Queue(),
        text_output_queue=queue.Queue(),
        should_listen=threading.Event(),
        cancel_scope=CancelScope(),
        speculative_turns=None,
        pipeline_index=2,
        sample_rate=16000,
        enable_live_transcription=False,
        live_transcription_update_interval=0.5,
    )
    handler = spec.create_handler(ctx, config)
    try:
        assert isinstance(handler, DuplexKVLanguageModelHandler)
        assert handler.bridge_url == "http://127.0.0.1:8080"
        assert handler.profile_name == "gemma4-e4b"
        # No socket is opened by construction: the bridge stays lazy.
        assert handler._bridge is None
    finally:
        handler.cleanup()


# ── Pure payload helpers ──────────────────────────────────────────────────────


def test_messages_to_persona_flattens_history_and_excludes_last_user():
    messages = [
        {"role": "system", "content": "SYS"},
        {"role": "user", "content": "Ich heisse Joe."},
        {"role": "assistant", "content": "Hallo Joe."},
        {"role": "user", "content": "Wie geht es?"},
    ]
    persona = messages_to_persona(messages, "INSTR")
    assert "INSTR" in persona
    assert "SYS" in persona
    assert "User: Ich heisse Joe." in persona
    assert "Assistant: Hallo Joe." in persona
    assert "Wie geht es?" not in persona

    full = messages_to_persona(messages, exclude_last_user=False)
    assert "Wie geht es?" in full


def test_extract_latest_user_text_supports_content_parts():
    assert extract_latest_user_text(None) == ""
    assert extract_latest_user_text([]) == ""
    messages = [
        {"role": "assistant", "content": "hi"},
        {"role": "user", "content": [{"type": "text", "text": "Multipart"}]},
    ]
    assert extract_latest_user_text(messages) == "Multipart"


def test_build_reset_payload_matches_bridge_schema():
    messages = [{"role": "user", "content": "Hallo"}]
    payload = build_reset_payload(
        messages,
        instructions="P",
        tools=None,
        session_id="sid-1",
        reset_system_prompt=True,
        step_ms=240,
    )
    assert payload["persona_prompt"] == "P"
    assert payload["session_id"] == "sid-1"
    assert payload["step_ms"] == 240
    assert "tools" not in payload

    with_tools = build_reset_payload(messages, tools=[{"type": "function"}])
    assert with_tools["tools"] == [{"type": "function"}]

    skipped = build_reset_payload(messages, reset_system_prompt=False)
    assert skipped["persona_prompt"] is None


def test_build_speak_payload_safe_defaults_and_overrides():
    payload = build_speak_payload()
    assert payload["max_tokens"] == 180
    assert payload["prefill_text"] == ""
    assert payload["prefill_is_complete"] is False

    payload = build_speak_payload(
        max_tokens=7,
        temperature=0.2,
        recent_bc=[" mm ", "", "ok"],
        prefill_text="x",
        prefill_is_complete=True,
    )
    assert payload["max_tokens"] == 7
    assert payload["temperature"] == 0.2
    assert payload["recent_bc"] == ["mm", "ok"]
    assert payload["prefill_text"] == "x"
    assert payload["prefill_is_complete"] is True


def test_resolve_session_id_prefers_trace_then_fallback():
    assert resolve_session_id(SimpleNamespace(trace_session_id="trace-1"), "fb") == "trace-1"
    assert resolve_session_id(SimpleNamespace(trace_session_id=None), "fb") == "fb"
    assert resolve_session_id(SimpleNamespace(), "fb") == "fb"


# ── process() queue-contract behaviour ────────────────────────────────────────


def test_process_streams_tokens_and_ends_with_end_of_response():
    fake = FakeBridge()
    handler = make_handler(fake)
    request = make_request()

    outputs = list(handler.process(request))

    chunks = [o for o in outputs if isinstance(o, LLMResponseChunk)]
    ends = [o for o in outputs if isinstance(o, EndOfResponse)]
    assert len(chunks) == 2
    assert "".join(c.text for c in chunks) == "Hallo Welt"
    assert len(ends) == 1
    end = outputs[-1]
    assert end is ends[0]
    assert end.turn_id == "turn-1"
    assert end.turn_revision == 0
    assert end.response_key == request.response_key
    assert end.cancel_generation is None
    assert end.error is None
    assert chunks[0].runtime_config is request.runtime_config
    assert chunks[0].language_code == "de"

    # reset -> push_probe(text) -> speak_stream, in that order.
    assert len(fake.reset_calls) == 1
    reset_payload = fake.reset_calls[0]
    assert "Du bist ein Roboter." in reset_payload["persona_prompt"]
    assert reset_payload["session_id"]
    assert "tools" not in reset_payload
    assert len(fake.probe_calls) == 1
    assert fake.probe_calls[0]["text"] == "Hallo"
    assert fake.probe_calls[0]["session_id"] == reset_payload["session_id"]
    assert len(fake.speak_calls) == 1
    assert fake.speak_calls[0]["max_tokens"] == 180
    assert fake.cancel_calls == []


def test_empty_turn_emits_single_end_and_never_touches_bridge():
    fake = FakeBridge()
    handler = make_handler(fake)
    request = make_request(text=None)

    outputs = list(handler.process(request))

    assert len(outputs) == 1
    assert isinstance(outputs[0], EndOfResponse)
    assert outputs[0].turn_id == "turn-1"
    assert fake.reset_calls == []
    assert fake.probe_calls == []
    assert fake.speak_calls == []
    assert fake.cancel_calls == []


def test_cancel_scope_stale_during_stream_cancels_bridge_and_closes_turn():
    scope = CancelScope()
    fake = FakeBridge()

    def cancel_when_speak_starts(_bridge):
        scope.cancel()

    fake.on_speak = cancel_when_speak_starts
    handler = make_handler(fake, cancel_scope=scope)

    outputs = list(handler.process(make_request()))

    assert len(fake.cancel_calls) == 1
    assert "session_id" in fake.cancel_calls[0]
    chunks = [o for o in outputs if isinstance(o, LLMResponseChunk)]
    ends = [o for o in outputs if isinstance(o, EndOfResponse)]
    assert chunks == []
    assert len(ends) == 1
    assert ends[0].cancel_generation == 0


def test_preset_stop_event_cancels_before_user_probe():
    stop_event = threading.Event()
    stop_event.set()
    fake = FakeBridge()
    handler = make_handler(fake, cancel_scope=CancelScope(), stop_event=stop_event)

    outputs = list(handler.process(make_request()))

    assert len(fake.reset_calls) == 1
    assert fake.probe_calls == []
    assert fake.speak_calls == []
    assert len(fake.cancel_calls) == 1
    ends = [o for o in outputs if isinstance(o, EndOfResponse)]
    assert len(ends) == 1
    assert ends[0].cancel_generation == 0


def test_bridge_unavailable_is_wrapped_with_operational_guidance():
    fake = FakeBridge()
    fake.reset_error = KVBridgeUnavailable("connection refused")
    handler = make_handler(fake)

    with pytest.raises(KVBridgeError) as exc_info:
        list(handler.process(make_request()))

    message = str(exc_info.value)
    assert "http://bridge.test:8080" in message
    assert "check_duplex_kv_env.py" in message
    assert "streaming-kv-probe-deployment-CN.md" in message
    assert isinstance(exc_info.value.__cause__, KVBridgeUnavailable)


def test_cleanup_closes_injected_bridge():
    fake = FakeBridge()
    handler = make_handler(fake)
    handler.cleanup()
    assert fake.closed is True


def test_setup_accepts_full_normalized_registry_config():
    """The exact key set produced by BackendSpec.normalize must bind cleanly."""
    spec = LLM_BACKENDS["duplex-kv"]
    config = spec.normalize(DuplexKVLanguageModelArguments())
    config["cancel_scope"] = CancelScope()
    config["speculative_turns"] = None
    handler = DuplexKVLanguageModelHandler(
        threading.Event(), queue.Queue(), queue.Queue(), setup_kwargs=config
    )
    assert handler.enable_tools is False
    assert handler.reset_system_prompt is True
    assert handler.gen_kwargs == {}
    handler.cleanup()
