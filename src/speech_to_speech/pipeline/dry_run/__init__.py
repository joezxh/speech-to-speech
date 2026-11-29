"""Pipeline dry-run scaffold (M6 §6.5).

Driver + mock frame generator for a pure-drive dry-run. NO real pipeline
handlers are loaded here — the mock driver emits one hand-authored sequence
of turn frames, and the driver collects whatever the MetricBus receives. The
real-engine integration (load spec → build handler graph → drive it) lands
after M7's video nodes exist; this scaffold focuses on giving the CI an
``importable`` and ``-m invokable`` entrypoint with deterministic output.

Usage::

    python -m speech_to_speech.pipeline.dry_run --turns 3 --frames-per-turn 4

Exit 0 + prints JSON: a list of SSE frame dicts plus a summary.
"""

from __future__ import annotations

import argparse
import json
from typing import Any

from speech_to_speech.pipeline.observe.clock import ClockAnchor
from speech_to_speech.pipeline.observe.hooks import (
    clear_metric_bus,
    emit_pipeline_event,
    get_metric_bus,
    register_metric_bus,
)
from speech_to_speech.pipeline.observe.mirror import MetricBus


# ── mock pipeline event (no real engine dependency) ────────────────────────


class _MockPipelineEvent:
    """Lightweight stand-in for real PipelineEvents (SpeechStartedEvent, etc.).

    Only exposes the fields that :func:`emit_pipeline_event` reads
    (node_id / turn_id / turn_revision / reason / reopened / response_key /
    message). Kind is carried on the ``kind`` attribute, which the projection
    reads via ``type(event).__name__`` → ``_PIPELINE_EVENT_KIND`` map — so the
    class **name** must match the map's keys.
    """

    __slots__ = ("turn_id", "turn_revision", "node_id", "reopened", "reason",
                 "response_key", "message")

    def __init__(
        self,
        *,
        turn_id: str,
        turn_revision: int = 1,
        node_id: str | None = None,
        reopened: bool = False,
        reason: str | None = None,
        response_key: str | None = None,
        message: str | None = None,
    ) -> None:
        self.turn_id = turn_id
        self.turn_revision = turn_revision
        self.node_id = node_id
        self.reopened = reopened
        self.reason = reason
        self.response_key = response_key
        self.message = message


class SpeechStartedEvent(_MockPipelineEvent):       # noqa: N801 — mirrors real engine class name
    pass


class SpeechStoppedEvent(_MockPipelineEvent):       # noqa: N801
    pass


class PartialTranscriptionEvent(_MockPipelineEvent):  # noqa: N801
    pass


class TranscriptionCompletedEvent(_MockPipelineEvent):  # noqa: N801
    pass


class AssistantResponseDoneEvent(_MockPipelineEvent):  # noqa: N801
    pass


class ResponseFailedEvent(_MockPipelineEvent):       # noqa: N801
    pass


# Class name → Python class (projection reads `type(event).__name__`).
_KIND_CLASS: dict[str, type[_MockPipelineEvent]] = {
    "SpeechStartedEvent": SpeechStartedEvent,
    "SpeechStoppedEvent": SpeechStoppedEvent,
    "PartialTranscriptionEvent": PartialTranscriptionEvent,
    "TranscriptionCompletedEvent": TranscriptionCompletedEvent,
    "AssistantResponseDoneEvent": AssistantResponseDoneEvent,
    "ResponseFailedEvent": ResponseFailedEvent,
}


# ── mock driver ────────────────────────────────────────────────────────────


def build_mock_event_sequence(num_turns: int, frames_per_turn: int) -> list[_MockPipelineEvent]:
    """Deterministic frame sequence for N turns × M frames each.

    The last frame of each turn is always ResponseDoneEvent (or ResponseFailedEvent
    10% chance); preceding frames are a mix of speech_started → partial →
    stt_final → speech_stopped cycles scaled to the requested count.
    """
    events: list[_MockPipelineEvent] = []
    for turn_i in range(num_turns):
        tid = f"mock-turn-{turn_i}"
        rev = 2 if turn_i == 0 else 1  # first turn gets a reopen (rev=2)
        events.append(SpeechStartedEvent(turn_id=tid, turn_revision=rev, node_id="vad",
                                         reopened=(rev == 2)))
        # middle frames
        for f_i in range(max(0, frames_per_turn - 2)):
            cls = [PartialTranscriptionEvent, PartialTranscriptionEvent,
                   TranscriptionCompletedEvent][f_i % 3]
            events.append(cls(turn_id=tid, turn_revision=rev, node_id="stt"))
        events.append(SpeechStoppedEvent(turn_id=tid, turn_revision=rev, node_id="vad"))
        # final frame (response done/failed)
        final = AssistantResponseDoneEvent(turn_id=tid, turn_revision=rev,
                                           node_id="llm",
                                           response_key=f"resp-{tid}")
        events.append(final)
    return events


# ── driver ──────────────────────────────────────────────────────────────────


class DryRunDriver:
    """Orchestrator: mock driver → MetricBus → frame collection.

    Construct with a ``MetricBus`` instance (real or fake); the driver
    registers hooks, emits mock events, and collects the resulting frames.
    Call ``run()`` to emit; call ``frames`` / ``summary`` after.
    """

    def __init__(self, num_turns: int = 3, frames_per_turn: int = 4) -> None:
        self.num_turns = max(1, int(num_turns))
        self.frames_per_turn = max(2, int(frames_per_turn))
        self.bus = MetricBus()
        self.clock = ClockAnchor()
        self._collected: list[dict[str, Any]] = []

    # ── run ────────────────────────────────────────────────────────────────
    def run(self, conn_id: str = "mock-conn-1") -> list[dict[str, Any]]:
        """Register bus → subscribe → emit mock events → drain frames → unregister."""
        clear_metric_bus()
        register_metric_bus(self.bus, self.clock)
        try:
            bus = get_metric_bus()
            assert bus is self.bus
            self._collected.clear()

            sid, _q = bus.subscribe()
            events = build_mock_event_sequence(self.num_turns, self.frames_per_turn)

            for evt in events:
                emit_pipeline_event(conn_id, evt)

            self._collected = bus.drain(sid)
            bus.unsubscribe(sid)
            return self._collected
        finally:
            clear_metric_bus()

    # ── result accessors ──────────────────────────────────────────────────
    @property
    def frames(self) -> list[dict[str, Any]]:
        return self._collected

    def summary(self) -> dict[str, Any]:
        kinds: dict[str, int] = {}
        turns: set[str] = set()
        for f in self._collected:
            kinds[f.get("kind", "unknown")] = kinds.get(f.get("kind", "unknown"), 0) + 1
            if f.get("turn_id"):
                turns.add(f["turn_id"])
        return {
            "num_turns_requested": self.num_turns,
            "frames_per_turn_requested": self.frames_per_turn,
            "actual_turns": len(turns),
            "total_frames": len(self._collected),
            "kind_counts": kinds,
            "all_frames": self._collected,
        }


def from_args(argv: list[str] | None = None) -> int:
    """CLI entry: parse argv, run driver, print summary JSON, exit code 0."""
    parser = argparse.ArgumentParser(prog="python -m speech_to_speech.pipeline.dry_run")
    parser.add_argument("--turns", type=int, default=3, help="Number of mock turns to drive")
    parser.add_argument("--frames-per-turn", type=int, default=4,
                        help="Approximate frames per turn (driver scales real count)")
    parser.add_argument("--pretty", action="store_true", default=True)
    args = parser.parse_args(argv)

    driver = DryRunDriver(num_turns=args.turns, frames_per_turn=args.frames_per_turn)
    driver.run()
    summary = driver.summary()
    print(json.dumps(summary, indent=2 if args.pretty else None, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(from_args())
