"""Unit tests for the ``gemma4-mmproj`` LLM backend (W4 spec B).

Covers registry/capability wiring, the float32 PCM chunker, the audio probe
path, and the one-shot text-only fallback when the deployed bridge lacks
mmproj/audio support. Everything runs in-process with a FakeBridge.

Run:
    set PYTHONPATH=src
    .venv\\Scripts\\python.exe -m pytest tests/test_gemma4_mmproj_backend.py -q
"""

from __future__ import annotations

import base64
import queue
import threading
from dataclasses import fields

import numpy as np
import pytest
from openai.types.realtime.realtime_session_create_request import RealtimeSessionCreateRequest

from speech_to_speech.LLM.duplex_kv_bridge_client import (
    KVBridgeError,
    KVBridgeStatusError,
    KVBridgeUnavailable,
)
from speech_to_speech.LLM.gemma4_mmproj_language_model_handler import (
    Gemma4MmprojLanguageModelHandler,
    chunk_pcm_f32,
    is_audio_capability_error,
)
from speech_to_speech.arguments_classes.gemma4_mmproj_language_model_arguments import (
    Gemma4MmprojLanguageModelArguments,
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


class FakeBridge:
    def __init__(self, events=None):
        self.events = events or [
            {"event": "token", "text": "Ja "},
            {"event": "token", "text": "bitte"},
            {"event": "done", "text": "Ja bitte"},
        ]
        self.reset_calls = []
        self.probe_calls = []
        self.speak_calls = []
        self.cancel_calls = []

    def reset(self, payload=None):
        self.reset_calls.append(payload)
        return {"ok": True}

    def push_probe(self, text=None, pcm_f32_b64=None, session_id=None, extra=None, generate_bc=None):
        self.probe_calls.append({"text": text, "pcm": pcm_f32_b64, "session_id": session_id})
        return {"probed": True}

    def speak_stream(self, payload):
        self.speak_calls.append(payload)
        for event in self.events:
            yield event

    def cancel(self, payload=None):
        self.cancel_calls.append(payload)
        return {"cancelled": True}

    def close(self):
        pass


def make_request(*, audio=None, audio_sample_rate=24000, text="Hallo"):
    chat = Chat(10)
    if text is not None:
        chat.add_item(make_user_message(text))
    return GenerateResponseRequest(
        runtime_config=RuntimeConfig(
            chat=chat,
            session=RealtimeSessionCreateRequest(type="realtime", instructions="SYS"),
        ),
        language_code="de",
        turn_id="g1",
        turn_revision=0,
        audio=audio,
        audio_sample_rate=audio_sample_rate,
    )


def make_gemma_handler(fake=None, **setup):
    fake = fake or FakeBridge()
    kwargs = dict(bridge_url="http://bridge.test:8080", bridge_client=fake)
    kwargs.update(setup)
    handler = Gemma4MmprojLanguageModelHandler(
        threading.Event(), queue.Queue(), queue.Queue(), setup_kwargs=kwargs
    )
    return handler, fake


# ── Registry ─────────────────────────────────────────────────────────────────


def test_registry_exposes_gemma4_mmproj_with_audio_capability():
    spec = LLM_BACKENDS["gemma4-mmproj"]
    assert spec.name == "gemma4-mmproj"
    assert spec.config_type is Gemma4MmprojLanguageModelArguments
    assert spec.models == ()
    assert spec.capabilities.supports_audio_input is True
    assert spec.capabilities.supports_llm_proxy is False

    choices = {f.name: f for f in fields(ModuleArguments)}["llm_backend"].metadata["choices"]
    assert "gemma4-mmproj" in choices
    assert tuple(LLM_BACKENDS) == tuple(choices)


def test_registry_factory_builds_gemma_handler_with_audio_defaults():
    spec = LLM_BACKENDS["gemma4-mmproj"]
    config = spec.normalize(Gemma4MmprojLanguageModelArguments())
    ctx = HandlerContext(
        stop_event=threading.Event(),
        queue_in=queue.Queue(),
        queue_out=queue.Queue(),
        text_output_queue=queue.Queue(),
        should_listen=threading.Event(),
        cancel_scope=CancelScope(),
        speculative_turns=None,
        pipeline_index=3,
        sample_rate=24000,
        enable_live_transcription=False,
        live_transcription_update_interval=0.5,
    )
    handler = spec.create_handler(ctx, config)
    try:
        assert isinstance(handler, Gemma4MmprojLanguageModelHandler)
        assert handler.audio_enabled is True
        assert handler.input_sample_rate == 24000
        assert handler.chunk_ms == 240
        assert handler.text_only_fallback is True
        assert handler.stt_enabled is False
        assert handler._bridge is None
    finally:
        handler.cleanup()


# ── Pure chunker ─────────────────────────────────────────────────────────────


def test_chunk_pcm_f32_splits_known_length_and_roundtrips():
    sample_rate = 24000
    samples_per_chunk = sample_rate * 240 // 1000  # 5760
    assert samples_per_chunk == 5760

    audio = np.linspace(-1.0, 1.0, sample_rate, dtype=np.float32)  # exactly 1 s
    chunks = chunk_pcm_f32(audio, sample_rate, 240)

    assert len(chunks) == 5  # ceil(24000 / 5760)
    reconstructed = []
    for index, chunk_b64 in enumerate(chunks):
        raw = base64.b64decode(chunk_b64)
        expected_samples = min(samples_per_chunk, sample_rate - index * samples_per_chunk)
        assert len(raw) == expected_samples * 4
        block = np.frombuffer(raw, dtype="<f4")
        assert block.dtype == np.float32
        reconstructed.append(block)

    merged = np.concatenate(reconstructed)
    assert merged.shape == (sample_rate,)
    np.testing.assert_allclose(merged, audio, rtol=0.0, atol=1e-6)


def test_chunk_pcm_f32_handles_empty_and_multichannel_flatten():
    assert chunk_pcm_f32(np.zeros((0,), dtype=np.float32)) == []

    stereo = np.zeros((2, 100), dtype=np.float32)
    chunks = chunk_pcm_f32(stereo, 24000, 240)
    assert len(chunks) == 1
    assert len(base64.b64decode(chunks[0])) == 200 * 4


def test_argument_defaults_match_chunk_contract():
    assert Gemma4MmprojLanguageModelArguments.input_sample_rate == 24000
    assert Gemma4MmprojLanguageModelArguments.chunk_ms == 240
    assert Gemma4MmprojLanguageModelArguments.audio_enabled is True
    assert Gemma4MmprojLanguageModelArguments.text_only_fallback is True
    assert Gemma4MmprojLanguageModelArguments.stt_enabled is False


# ── Audio probe path ─────────────────────────────────────────────────────────


def test_audio_request_is_chunked_into_pcm_probes_without_duplicate_text():
    handler, fake = make_gemma_handler()
    audio = np.zeros(24000, dtype=np.float32)
    request = make_request(audio=audio, audio_sample_rate=24000)

    outputs = list(handler.process(request))

    pcm_calls = [c for c in fake.probe_calls if c["pcm"] is not None]
    text_calls = [c for c in fake.probe_calls if c["text"] is not None]
    assert len(pcm_calls) == 5
    assert text_calls == []
    for call in pcm_calls:
        decoded = base64.b64decode(call["pcm"])
        assert len(decoded) % 4 == 0
        assert call["session_id"] == fake.reset_calls[0]["session_id"]

    chunks = [o for o in outputs if isinstance(o, LLMResponseChunk)]
    assert "".join(c.text for c in chunks) == "Ja bitte"
    assert isinstance(outputs[-1], EndOfResponse)
    assert outputs[-1].turn_id == "g1"
    assert len(fake.speak_calls) == 1


def test_audio_disabled_uses_text_probe_even_when_pcm_present():
    handler, fake = make_gemma_handler(audio_enabled=False)
    request = make_request(audio=np.zeros(480, dtype=np.float32))

    list(handler.process(request))

    assert [c for c in fake.probe_calls if c["pcm"] is not None] == []
    text_calls = [c for c in fake.probe_calls if c["text"] == "Hallo"]
    assert len(text_calls) == 1


# ── Capability detection / fallback ──────────────────────────────────────────


def test_is_audio_capability_error_classifies_status_and_body():
    assert is_audio_capability_error(KVBridgeStatusError(415, "Unsupported Media Type: audio/wav"))
    assert is_audio_capability_error(KVBridgeStatusError(501, "mmproj audio path disabled"))
    assert is_audio_capability_error(KVBridgeStatusError(400, "pcm_f32_b64: unsupported modality"))

    assert not is_audio_capability_error(KVBridgeStatusError(500, "internal failure"))
    assert not is_audio_capability_error(KVBridgeStatusError(400, "bad request: max_tokens"))
    assert not is_audio_capability_error(KVBridgeUnavailable("refused"))
    assert not is_audio_capability_error(RuntimeError("boom"))


def _install_audio_rejecting_push(fake, status=400, body="mmproj audio/pcm input unsupported"):
    state = {"pcm_attempts": 0, "text_attempts": 0}
    original_push = fake.push_probe

    def push(text=None, pcm_f32_b64=None, session_id=None, **kwargs):
        if pcm_f32_b64 is not None:
            state["pcm_attempts"] += 1
            raise KVBridgeStatusError(status, body, "/v1/duplex/turn/push_probe")
        state["text_attempts"] += 1
        return original_push(text=text, pcm_f32_b64=pcm_f32_b64, session_id=session_id)

    fake.push_probe = push
    return state


def test_audio_capability_error_falls_back_to_text_once_and_completes_turn():
    handler, fake = make_gemma_handler(text_only_fallback=True)
    state = _install_audio_rejecting_push(fake)
    request = make_request(audio=np.zeros(5760, dtype=np.float32))

    outputs = list(handler.process(request))

    # The first PCM chunk is rejected; the handler degrades and pushes text.
    assert state["pcm_attempts"] == 1
    assert state["text_attempts"] == 1
    assert handler._audio_fallback_used is True
    text_probes = [c for c in fake.probe_calls if c["text"] == "Hallo"]
    assert len(text_probes) == 1
    assert any(isinstance(o, LLMResponseChunk) and o.text for o in outputs)
    assert isinstance(outputs[-1], EndOfResponse)
    assert outputs[-1].error is None


def test_text_fallback_is_latched_for_subsequent_turns():
    handler, fake = make_gemma_handler(text_only_fallback=True)
    state = _install_audio_rejecting_push(fake)

    list(handler.process(make_request(audio=np.zeros(5760, dtype=np.float32))))
    list(handler.process(make_request(audio=np.zeros(5760, dtype=np.float32))))

    # Only the first turn attempts PCM; after latching, both turns use text.
    assert state["pcm_attempts"] == 1
    assert state["text_attempts"] == 2


def test_audio_capability_error_without_fallback_raises_with_guidance():
    handler, fake = make_gemma_handler(text_only_fallback=False)
    _install_audio_rejecting_push(fake, status=501, body="mmproj audio not implemented")
    request = make_request(audio=np.zeros(5760, dtype=np.float32))

    with pytest.raises(KVBridgeError) as exc_info:
        list(handler.process(request))

    message = str(exc_info.value)
    assert "check_duplex_kv_env.py" in message
    assert "mmproj" in message
    assert handler._audio_fallback_used is False


def test_non_audio_status_error_is_not_swallowed_by_fallback():
    handler, fake = make_gemma_handler(text_only_fallback=True)
    _install_audio_rejecting_push(fake, status=500, body="internal decoder error")
    request = make_request(audio=np.zeros(5760, dtype=np.float32))

    with pytest.raises(KVBridgeError):
        list(handler.process(request))

    assert handler._audio_fallback_used is False
