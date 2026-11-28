"""Role lookup replaces positional index and isinstance/class-name scans (M0)."""

from __future__ import annotations

from queue import Queue
from threading import Event
from types import SimpleNamespace

import pytest

from speech_to_speech.api.openai_realtime.pipeline_unit import PipelineUnit
from speech_to_speech.embedded_ser import _pool_sensevoice_handler
from speech_to_speech.pipeline.ports import PortRegistry


def _unit_with_stt(stt_handler, decoys=()) -> PipelineUnit:
    ports = PortRegistry()
    ports.register_role("stt", stt_handler)
    # The chain is deliberately out of order: decoys first, the real stt last.
    return PipelineUnit.model_construct(index=0, handlers=[*decoys, stt_handler], ports=ports)


def test_pool_sensevoice_handler_uses_role():
    sensevoice = type("SenseVoiceSTTHandler", (), {})()
    decoy = type("SenseVoiceSTTHandler", (), {})()
    unit = _unit_with_stt(sensevoice, decoys=[decoy])

    assert _pool_sensevoice_handler([unit]) is sensevoice


def test_pool_sensevoice_handler_none_when_stt_is_not_sensevoice():
    other = type("Qwen3ASRSTTHandler", (), {})()
    decoy = type("SenseVoiceSTTHandler", (), {})()
    unit = _unit_with_stt(other, decoys=[decoy])

    assert _pool_sensevoice_handler([unit]) is None


def test_pool_sensevoice_handler_scans_later_units():
    first = _unit_with_stt(type("Qwen3ASRSTTHandler", (), {})())
    sensevoice = type("SenseVoiceSTTHandler", (), {})()
    second = _unit_with_stt(sensevoice)

    assert _pool_sensevoice_handler([first, second]) is sensevoice


def test_pool_sensevoice_handler_tolerates_units_without_ports():
    bare = SimpleNamespace(handlers=[type("SenseVoiceSTTHandler", (), {})()])
    unit = PipelineUnit.model_construct(index=0, handlers=[])

    assert _pool_sensevoice_handler([bare, unit, object()]) is None
    assert _pool_sensevoice_handler(None) is None


def _scrambled_unit(monkeypatch):
    from speech_to_speech import s2s_pipeline
    from speech_to_speech.arguments_classes.module_arguments import ModuleArguments
    from speech_to_speech.arguments_classes.vad_arguments import VADHandlerArguments
    from speech_to_speech.backend_registry import LLM_BACKENDS, STT_BACKENDS, TTS_BACKENDS, BackendSelection

    def stand_in(name):
        return SimpleNamespace(name=name, queue_out=Queue())

    vad, stt, lm, lm_processor, tts = (stand_in(name) for name in ("vad", "stt", "llm", "lm_processor", "tts"))
    roles = {"vad": vad, "stt": stt, "llm": lm, "lm_processor": lm_processor, "tts": tts}
    # Chain order says nothing about which handler plays which stage.
    handlers = [tts, lm_processor, lm, stt, vad]
    monkeypatch.setattr(s2s_pipeline, "_build_handlers", lambda **_kwargs: (handlers, roles))
    unit = s2s_pipeline._build_pipeline_unit(
        index=0,
        stop_event=Event(),
        module_kwargs=ModuleArguments(),
        vad_handler_kwargs=VADHandlerArguments(),
        stt_backend=BackendSelection(STT_BACKENDS["openai"], {}),
        llm_backend=BackendSelection(LLM_BACKENDS["chat-completions"], {}),
        tts_backend=BackendSelection(TTS_BACKENDS["openai"], {}),
    )
    return unit, roles


def test_stage_handlers_are_found_by_role_not_position(monkeypatch):
    unit, roles = _scrambled_unit(monkeypatch)

    assert unit.ports.queue("stt_output") is roles["stt"].queue_out
    assert unit.ports.queue("tts_output") is roles["tts"].queue_out
    assert [unit.by_role(role) for role in ("vad", "stt", "llm", "tts")] == [
        roles["vad"],
        roles["stt"],
        roles["llm"],
        roles["tts"],
    ]


def test_assembly_without_stage_roles_fails_loudly(monkeypatch):
    from speech_to_speech import s2s_pipeline
    from speech_to_speech.arguments_classes.module_arguments import ModuleArguments
    from speech_to_speech.arguments_classes.vad_arguments import VADHandlerArguments
    from speech_to_speech.backend_registry import LLM_BACKENDS, STT_BACKENDS, TTS_BACKENDS, BackendSelection

    handlers = [SimpleNamespace(queue_out=Queue()) for _ in range(6)]
    monkeypatch.setattr(s2s_pipeline, "_build_handlers", lambda **_kwargs: (handlers, {}))
    with pytest.raises(RuntimeError, match="stt"):
        s2s_pipeline._build_pipeline_unit(
            index=0,
            stop_event=Event(),
            module_kwargs=ModuleArguments(),
            vad_handler_kwargs=VADHandlerArguments(),
            stt_backend=BackendSelection(STT_BACKENDS["openai"], {}),
            llm_backend=BackendSelection(LLM_BACKENDS["chat-completions"], {}),
            tts_backend=BackendSelection(TTS_BACKENDS["openai"], {}),
        )
