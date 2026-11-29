"""M5 Task C: additive data-path turn-frame hooks (spec §6.3)."""

from __future__ import annotations

import pytest

from speech_to_speech.pipeline.observe.hooks import (
    clear_metric_bus,
    emit_pipeline_event,
    emit_turn_frame,
    get_metric_bus,
    project_pipeline_event,
    register_metric_bus,
)
from speech_to_speech.pipeline.observe.mirror import MetricBus


@pytest.fixture(autouse=True)
def _reset_global_bus():
    clear_metric_bus()
    yield
    clear_metric_bus()


def _evt(name: str, **fields):
    """Lightweight fake whose type name matches a real PipelineEvent class."""
    return type(name, (), fields)()


@pytest.mark.parametrize(
    "name,fields,kind,extra",
    [
        ("SpeechStartedEvent",
         {"turn_id": "t", "turn_revision": 0, "reopened": True, "node_id": "vad"},
         "speech_started", {"reason": "reopen"}),
        ("SpeechStartedEvent", {"turn_id": "t", "reopened": False},
         "speech_started", {}),
        ("SpeechStoppedEvent", {"turn_id": "t", "turn_revision": 1},
         "speech_stopped", {}),
        ("PartialTranscriptionEvent", {"turn_id": "t"},
         "partial_transcription", {}),
        ("TranscriptionCompletedEvent", {"turn_id": "t", "turn_revision": 2},
         "stt_final", {}),
        ("TranscriptionFailedEvent", {"turn_id": "t", "message": "boom"},
         "stt_failed", {"reason": "boom"}),
        ("AudioInputCompletedEvent", {"turn_id": "t"},
         "audio_input_completed", {}),
        ("AssistantResponseDoneEvent", {"turn_id": "t", "response_key": "rk"},
         "response_done", {"response_key": "rk"}),
        ("AssistantToolCallReadyEvent", {"turn_id": "t", "response_key": "rk"},
         "tool_call_ready", {"response_key": "rk"}),
        ("ResponseFailedEvent",
         {"turn_id": "t", "response_key": "rk", "message": "err"},
         "response_failed", {"reason": "err", "response_key": "rk"}),
    ],
)
def test_project_pipeline_event_mapping(name, fields, kind, extra):
    frame = project_pipeline_event("c1", _evt(name, **fields))
    assert frame is not None
    assert frame["type"] == "turn"
    assert frame["kind"] == kind
    assert frame["conn_id"] == "c1"
    for key, value in extra.items():
        assert frame[key] == value


def test_project_skips_unmapped_events():
    assert project_pipeline_event("c", _evt("TokenUsageEvent")) is None
    assert project_pipeline_event("c", _evt("AssistantOutputEvent")) is None
    assert project_pipeline_event("c", _evt("ResponseGenerationDoneEvent")) is None


def test_emit_is_noop_without_registered_bus():
    assert get_metric_bus() is None
    assert emit_pipeline_event("c1", _evt("SpeechStartedEvent", turn_id="t")) is None


def test_registered_bus_emits_turn_frame_with_ts_and_seq():
    bus = MetricBus()
    register_metric_bus(bus)
    assert get_metric_bus() is bus
    sid, _ = bus.subscribe()
    seq = emit_pipeline_event(
        "conn-9",
        _evt("SpeechStartedEvent", turn_id="t1", turn_revision=0,
             reopened=True, node_id="vad"),
    )
    assert seq == bus.seq
    frames = bus.drain(sid)
    assert len(frames) == 1
    f = frames[0]
    assert f["kind"] == "speech_started"
    assert f["conn_id"] == "conn-9"
    assert f["turn_id"] == "t1"
    assert f["node_id"] == "vad"
    assert f["reason"] == "reopen"
    assert f["seq"] == seq
    assert isinstance(f["ts_mono_ms"], int)
    assert isinstance(f["ts_wall_ms"], int)


def test_emit_turn_frame_defaults_type_and_stamps_ts():
    bus = MetricBus()
    register_metric_bus(bus)
    sid, _ = bus.subscribe()
    emit_turn_frame({"kind": "barge_in", "conn_id": "c", "response_key": "rk"})
    f = bus.drain(sid)[0]
    assert f["type"] == "turn"
    assert f["kind"] == "barge_in"
    assert f["response_key"] == "rk"
    assert "ts_mono_ms" in f and "ts_wall_ms" in f


def test_clear_disables_emission():
    bus = MetricBus()
    register_metric_bus(bus)
    clear_metric_bus()
    assert get_metric_bus() is None
    assert emit_pipeline_event("c", _evt("SpeechStartedEvent")) is None
    assert emit_turn_frame({"kind": "cancel"}) is None
