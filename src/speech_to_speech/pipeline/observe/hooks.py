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

import logging
import threading
from collections.abc import Callable
from typing import Any

from .clock import ClockAnchor
from .mirror import MetricBus

_logger = logging.getLogger(__name__)

_lock = threading.Lock()
_bus: MetricBus | None = None
_clock: ClockAnchor | None = None

# Additive observer listeners (W3 KV probe). Stored as an immutable tuple so
# fan-out on the hot path is lock-free; registration is rare and locked.
# Signature: listener(conn_id: str, event: PipelineEvent) -> None.
_listeners_lock = threading.Lock()
_event_listeners: tuple[Callable[[str, Any], None], ...] = ()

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


def add_pipeline_event_listener(fn: Callable[[str, Any], None]) -> None:
    """Register an additive observer for every pipeline event (W3).

    Listeners are invoked synchronously from :func:`emit_pipeline_event`, each
    isolated by try/except so one faulty observer can never break the main
    event dispatch. Duplicate registrations of the same callable are ignored.
    """
    global _event_listeners
    with _listeners_lock:
        if fn in _event_listeners:
            return
        _event_listeners = _event_listeners + (fn,)


def remove_pipeline_event_listener(fn: Callable[[str, Any], None]) -> None:
    """Remove a previously registered pipeline-event observer (no-op if absent)."""
    global _event_listeners
    with _listeners_lock:
        _event_listeners = tuple(item for item in _event_listeners if item is not fn)


def clear_pipeline_event_listeners() -> None:
    """Test/teardown seam: drop all additive listeners."""
    global _event_listeners
    with _listeners_lock:
        _event_listeners = ()


def _notify_event_listeners(conn_id: str, event: Any) -> None:
    # Lock-free snapshot read; empty tuple costs a single branch.
    listeners = _event_listeners
    if not listeners:
        return
    for fn in listeners:
        try:
            fn(conn_id, event)
        except Exception:  # noqa: BLE001 - observer isolation contract
            _logger.debug("pipeline event listener %r failed", fn, exc_info=True)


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
    # Additive observer fan-out runs for every event, including classes that
    # have no turn-frame projection (KV probe listener registers here).
    _notify_event_listeners(conn_id, event)
    frame = project_pipeline_event(conn_id, event)
    if frame is None:
        return None
    return emit_turn_frame(frame)
