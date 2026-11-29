"""Additive data-path turn-frame hooks (spec §6.3).

A process-global :class:`MetricBus` is registered by the realtime server
(``create_app``); the data path calls :func:`emit_pipeline_event` /
:func:`emit_turn_frame`, which are **no-ops when no bus is registered**. That
keeps v1 behavior byte-for-byte unchanged in modes that don't wire the bus
(flag-mode pipelines, unit tests): the only added cost on the hot path is a
``global is None`` check, and ``emit`` fans out to bounded queues without
blocking.

Projection is by event class **name** + ``getattr``, so this module imports no
engine event classes and stays unit-testable with lightweight fakes. Kinds not
covered by the pipeline-event vocabulary (``llm_first_token``,
``tts_first_audio``, ``vad_decision``, ``barge_in``, ``cancel``) are emitted
via :func:`emit_turn_frame` at their dedicated seams — or not at all, in which
case the frontend renders the spec-mandated "未采集" placeholder.
"""

from __future__ import annotations

import threading
from typing import Any

from .clock import ClockAnchor
from .mirror import MetricBus

_lock = threading.Lock()
_bus: MetricBus | None = None
_clock: ClockAnchor | None = None

# Internal PipelineEvent class name -> SSE turn frame kind (spec §6.3).
_PIPELINE_EVENT_KIND: dict[str, str] = {
    "SpeechStartedEvent": "speech_started",
    "SpeechStoppedEvent": "speech_stopped",
    "PartialTranscriptionEvent": "partial_transcription",
    "TranscriptionCompletedEvent": "stt_final",
    "TranscriptionFailedEvent": "stt_failed",
    "AudioInputCompletedEvent": "audio_input_completed",
    "AssistantResponseDoneEvent": "response_done",
    "AssistantToolCallReadyEvent": "tool_call_ready",
    "ResponseFailedEvent": "response_failed",
}


def register_metric_bus(bus: MetricBus, clock: ClockAnchor | None = None) -> None:
    """Wire the process bus + clock so data-path emits reach the SSE stream."""
    global _bus, _clock
    with _lock:
        _bus = bus
        _clock = clock or ClockAnchor()


def get_metric_bus() -> MetricBus | None:
    return _bus


def clear_metric_bus() -> None:
    """Test seam: reset the global registration (also isolates test runs)."""
    global _bus, _clock
    with _lock:
        _bus = None
        _clock = None


def project_pipeline_event(conn_id: str, event: Any) -> dict[str, Any] | None:
    """Map a pipeline event to a turn-frame dict, or None if not a turn kind.

    Reads fields by getattr so unmapped / legacy events degrade silently.
    """
    kind = _PIPELINE_EVENT_KIND.get(type(event).__name__)
    if kind is None:
        return None
    frame: dict[str, Any] = {"type": "turn", "kind": kind, "conn_id": conn_id}
    node_id = getattr(event, "node_id", None)
    if node_id is not None:
        frame["node_id"] = node_id
    turn_id = getattr(event, "turn_id", None)
    if turn_id is not None:
        frame["turn_id"] = turn_id
    rev = getattr(event, "turn_revision", None)
    if rev is not None:
        frame["rev"] = rev
    response_key = getattr(event, "response_key", None)
    if response_key is not None:
        frame["response_key"] = response_key
    if kind == "speech_started" and getattr(event, "reopened", False):
        frame["reason"] = "reopen"
    if kind in ("stt_failed", "response_failed"):
        reason = getattr(event, "message", None)
        if reason:
            frame["reason"] = str(reason)
    return frame


def emit_turn_frame(frame: dict[str, Any]) -> int | None:
    """Emit a turn frame (stamps ts + defaults type) — no-op without a bus."""
    bus = _bus
    if bus is None:
        return None
    enriched = dict(frame)
    enriched.setdefault("type", "turn")
    if _clock is not None and "ts_mono_ms" not in enriched:
        mono_ms, wall_ms = _clock.now()
        enriched.setdefault("ts_mono_ms", mono_ms)
        enriched.setdefault("ts_wall_ms", wall_ms)
    return bus.emit(enriched, category="turn")


def emit_pipeline_event(conn_id: str, event: Any) -> int | None:
    """Project + emit a pipeline event as a turn frame (no-op if unmapped)."""
    frame = project_pipeline_event(conn_id, event)
    if frame is None:
        return None
    return emit_turn_frame(frame)
