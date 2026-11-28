"""阶段重建器：原位替换 handler、重接外部引用（TDD RED → GREEN）。"""

from __future__ import annotations

from queue import Queue
from threading import Event
from types import SimpleNamespace

import pytest

from speech_to_speech.api.openai_realtime.pipeline_unit import PipelineUnit
from speech_to_speech.pipeline.ports import PortRegistry
from speech_to_speech.stage_context import StageContextStore
from speech_to_speech.stage_rebuild import StageRebuilder


class _Handler:
    def __init__(self, name: str) -> None:
        self.name = name
        self.retired = False
        self.stop_event = Event()

    def retire(self) -> None:
        self.retired = True


class _STTHandler(_Handler):
    pass


class _TTSHandler(_Handler):
    pass


class _ChatCompletionsLanguageModel(_Handler):
    pass


def _make_unit(*, bypass_notifier: bool = False, visemes: bool = False) -> PipelineUnit:
    """Notifier 形态：STT → 独立 stt_output → notifier → text_prompt。

    bypass 形态：STT 直接写 text_prompt，没有 notifier。visemes 形态：TTS 写
    STV 的输入队列而不是发送队列。
    """

    stt = _STTHandler("old-stt")
    lm = _ChatCompletionsLanguageModel("lm")
    tts = _TTSHandler("old-tts")
    lm_processor = SimpleNamespace(name="lm_processor")
    vad = SimpleNamespace(streaming_stt_sink=stt, window_partials_enabled=False)
    roles: dict[str, object] = {"vad": vad, "stt": stt, "llm": lm, "lm_processor": lm_processor, "tts": tts}
    handlers: list[object] = [vad, stt]
    spoken_prompt, text_prompt, lm_response, lm_processed, text_output, send_audio = (Queue() for _ in range(6))
    stt_output = text_prompt if bypass_notifier else Queue()
    if not bypass_notifier:
        notifier = SimpleNamespace(name="notifier")
        handlers.append(notifier)
        roles["transcription_notifier"] = notifier
    tts_output = Queue() if visemes else send_audio
    handlers.extend([lm, lm_processor, tts])
    if visemes:
        stv = _Handler("visemes")
        handlers.append(stv)
        roles["visemes"] = stv

    ports = PortRegistry()
    for name, queue in (
        ("spoken_prompt", spoken_prompt),
        ("stt_output", stt_output),
        ("text_prompt", text_prompt),
        ("lm_response", lm_response),
        ("lm_processed", lm_processed),
        ("tts_output", tts_output),
        ("send_audio", send_audio),
        ("text_output", text_output),
    ):
        ports.register_queue(name, queue)
    for role, handler in roles.items():
        ports.register_role(role, handler)

    return PipelineUnit.model_construct(
        index=3,
        stop_event=Event(),
        should_listen=Event(),
        cancel_scope=None,
        speculative_turns=None,
        handlers=handlers,
        output_queue=send_audio,
        text_prompt_queue=text_prompt,
        text_output_queue=text_output,
        ports=ports,
        stage_context=StageContextStore(
            stt=SimpleNamespace(name="qwen3-asr"),
            llm=SimpleNamespace(name="chat-completions"),
            tts=SimpleNamespace(name="qwen3-tts"),
        ),
    )


@pytest.fixture
def unit():
    return _make_unit()


def _capture_create(monkeypatch, name: str):
    captured: dict[str, object] = {}

    def fake_create(selection, context):
        captured["ctx"] = context
        handler = _Handler(name)
        handler.queue_in = context.queue_in
        handler.queue_out = context.queue_out
        handler.stop_event = context.stop_event
        return handler

    monkeypatch.setattr("speech_to_speech.stage_rebuild.create_backend_handler", fake_create)
    return captured


def test_rebuild_asr_replaces_stt_in_place_and_rewires_vad(unit, monkeypatch):
    captured = _capture_create(monkeypatch, "new-stt")
    monkeypatch.setattr("speech_to_speech.stage_rebuild.build_stt_handlers", lambda stt, ctx: [stt])
    notifier = unit.handlers[2]

    result = StageRebuilder().rebuild(unit, "asr")

    assert result["stage"] == "asr"
    assert unit.handlers[1].name == "new-stt"
    assert unit.handlers[0].streaming_stt_sink is unit.handlers[1]
    assert unit.handlers[2] is notifier
    assert len(unit.handlers) == 6
    assert captured["ctx"].queue_in is unit.ports.queue("spoken_prompt")
    assert captured["ctx"].queue_out is unit.ports.queue("stt_output")


def test_rebuild_asr_bypass_backend_outputs_to_text_prompt(monkeypatch):
    unit = _make_unit(bypass_notifier=True)
    captured = _capture_create(monkeypatch, "new-stt")
    monkeypatch.setattr("speech_to_speech.stage_rebuild.build_stt_handlers", lambda stt, ctx: [stt])

    StageRebuilder().rebuild(unit, "asr")

    assert captured["ctx"].queue_in is unit.ports.queue("spoken_prompt")
    assert captured["ctx"].queue_out is unit.ports.queue("text_prompt")


def test_rebuild_tts_replaces_tts_in_place(unit, monkeypatch):
    _capture_create(monkeypatch, "new-tts")

    result = StageRebuilder().rebuild(unit, "tts")

    assert result["stage"] == "tts"
    assert unit.handlers[-1].name == "new-tts"
    assert len(unit.handlers) == 6


def test_rebuild_tts_feeds_visemes_queue_when_enabled(monkeypatch):
    unit = _make_unit(visemes=True)
    captured = _capture_create(monkeypatch, "new-tts")

    StageRebuilder().rebuild(unit, "tts")

    assert captured["ctx"].queue_in is unit.ports.queue("lm_processed")
    assert captured["ctx"].queue_out is unit.ports.queue("tts_output")
    assert captured["ctx"].queue_out is not unit.ports.queue("send_audio")


def test_rebuild_reuses_unit_stop_event(unit, monkeypatch):
    tracker = object()
    unit.speculative_turns = tracker
    captured = _capture_create(monkeypatch, "new-tts")

    StageRebuilder().rebuild(unit, "tts")

    assert captured["ctx"].stop_event is unit.stop_event
    assert captured["ctx"].speculative_turns is tracker
    assert unit.stop_event.is_set() is False


def test_rebuild_falls_back_to_old_handler_stop_event(unit, monkeypatch):
    # 旧式 unit（没有 stop_event 字段）：复用旧 handler 的事件，且必须在 retire 之前取。
    old = unit.by_role("tts")
    old_stop_event = old.stop_event
    del unit.__dict__["stop_event"]
    captured = _capture_create(monkeypatch, "new-tts")

    StageRebuilder().rebuild(unit, "tts")

    assert captured["ctx"].stop_event is old_stop_event


def test_rebuild_carries_assembly_injected_attributes(unit, monkeypatch):
    old = unit.by_role("tts")
    old.pipeline_index = 3
    old.turn_latency_store = object()
    old.language_capabilities = object()
    old.window_partials_enabled = True
    _capture_create(monkeypatch, "new-tts")

    StageRebuilder().rebuild(unit, "tts")

    new = unit.handlers[-1]
    assert new.pipeline_index == 3
    assert new.turn_latency_store is old.turn_latency_store
    assert new.language_capabilities is old.language_capabilities
    assert new.window_partials_enabled is True


def test_rebuild_updates_role_registry(unit, monkeypatch):
    _capture_create(monkeypatch, "new-tts")

    StageRebuilder().rebuild(unit, "tts")

    assert unit.by_role("tts") is unit.handlers[-1]


def test_rebuild_asr_updates_role_registry(unit, monkeypatch):
    _capture_create(monkeypatch, "new-stt")

    StageRebuilder().rebuild(unit, "asr")

    assert unit.by_role("stt") is unit.handlers[1]
    assert unit.by_role("transcription_notifier").name == "notifier"


def test_rebuild_llm_handler_rebuild_uses_real_queues(monkeypatch):
    unit = _make_unit()
    captured = _capture_create(monkeypatch, "new-lm")

    result = StageRebuilder().rebuild(unit, "llm")

    assert result["mode"] == "handler_rebuild"
    assert captured["ctx"].queue_in is unit.ports.queue("text_prompt")
    assert captured["ctx"].queue_out is unit.ports.queue("lm_response")
    assert unit.by_role("llm").name == "new-lm"
    assert unit.handlers[-3].name == "new-lm"


def test_rebuild_llm_reconfigures_remote_client_in_place(unit):
    lm = unit.handlers[-3]
    calls = []
    lm.reconfigure = lambda: calls.append("reconfigure")

    result = StageRebuilder().rebuild(unit, "llm")

    assert result["mode"] == "client_reconfigure"
    assert calls == ["reconfigure"]
    assert unit.by_role("llm") is lm


def test_rebuild_without_ports_raises(monkeypatch):
    unit = _make_unit()
    unit.ports = PortRegistry()
    _capture_create(monkeypatch, "new-tts")

    with pytest.raises(KeyError):
        StageRebuilder().rebuild(unit, "tts")


def test_rebuild_rejects_handler_wired_to_foreign_queue(unit, monkeypatch):
    captured = {}

    def fake_create(selection, context):
        captured["ctx"] = context
        handler = _Handler("new-tts")
        handler.queue_in = Queue()
        handler.queue_out = context.queue_out
        handler.stop_event = context.stop_event
        return handler

    monkeypatch.setattr("speech_to_speech.stage_rebuild.create_backend_handler", fake_create)

    with pytest.raises(RuntimeError, match="rewire"):
        StageRebuilder().rebuild(unit, "tts")


def test_rebuild_unknown_stage_fails(unit):
    with pytest.raises(ValueError, match="stage"):
        StageRebuilder().rebuild(unit, "gpu")
