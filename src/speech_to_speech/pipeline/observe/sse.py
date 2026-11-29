"""Pure async generator for ``GET /internal/metrics/stream`` (spec §6.2).

Factored out of the FastAPI route so the SSE frame sequence, ``Last-Event-ID``
replay, cross-boot gap detection, and ping cadence are unit-testable without an
HTTP server. The route is a thin ``StreamingResponse`` wrapper around this.

Frame contract (§6.2): every frame except ``hello``/``ping`` carries a
monotonic ``seq`` assigned by the bus (turn/stats via ``emit``; graph/gap via
``allocate_seq`` so they never collide with concurrently produced frames).
``boot_id`` ties seq/replay to one process lifetime; a reconnect whose
``last_seq`` exceeds the current boot's seq is treated as a cross-boot resume
and answered with a ``gap`` (the console fills the hole from its archive).
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncIterator, Callable

from .mirror import MetricBus

GraphProvider = Callable[[], dict[str, Any] | None]


def _sse(event: str, data: dict[str, Any], *, seq: int | None = None) -> bytes:
    lines = [f"event: {event}"]
    if seq is not None:
        lines.append(f"id: {seq}")
    lines.append("data: " + json.dumps(data, ensure_ascii=False, default=str))
    return ("\n".join(lines) + "\n\n").encode("utf-8")


def _frame_event(frame: dict[str, Any]) -> bytes:
    event = str(frame.get("type") or "message")
    return _sse(event, frame, seq=frame.get("seq"))


def _graph_spec_hash(graph_provider: GraphProvider | None) -> str | None:
    if graph_provider is None:
        return None
    try:
        snap = graph_provider()
    except Exception:  # noqa: BLE001 — a flaky provider must not break hello
        return None
    if isinstance(snap, dict):
        return snap.get("spec_hash")
    return None


async def metrics_event_stream(
    bus: MetricBus,
    graph_provider: GraphProvider | None,
    last_seq: int,
    *,
    engine_version: str,
    instance_id: str | None,
    boot_id: str,
    ping_interval: float = 15.0,
    poll_interval: float = 0.1,
    max_empty_polls: int | None = None,
) -> AsyncIterator[bytes]:
    """Yield SSE wire bytes for one metrics-stream connection.

    ``max_empty_polls`` is a test-only termination hook: after that many
    consecutive polls with no new frames, the generator returns. In production
    it is ``None`` and the loop runs until the client disconnects.
    """
    # 1. hello — capability + identity handshake (no seq).
    yield _sse(
        "hello",
        {
            "protocol": 1,
            "engine_version": engine_version,
            "instance_id": instance_id,
            "boot_id": boot_id,
            "spec_hash": _graph_spec_hash(graph_provider),
            "replay_buffer": bus.replay_buffer_size,
        },
    )

    # 2. cross-boot resume: seq resets each process boot, so a last_seq ahead of
    #    this boot means the client was attached to a previous process.
    current_seq = bus.seq
    if last_seq > current_seq:
        yield _sse(
            "gap",
            {
                "type": "gap",
                "from_seq": 1,
                "to_seq": last_seq,
                "seq": bus.allocate_seq(),
                "boot_id": boot_id,
            },
        )
        last_seq = 0

    # 3. replay buffered turn frames since last_seq, reporting any evicted gap.
    frames, gap = bus.replay_since(last_seq)
    if gap is not None:
        yield _sse(
            "gap",
            {
                "type": "gap",
                "from_seq": gap[0],
                "to_seq": gap[1],
                "seq": bus.allocate_seq(),
                "boot_id": boot_id,
            },
        )
    for frame in frames:
        yield _frame_event(frame)

    # 4. subscribe to the live bus and send the initial graph snapshot.
    sid, _ = bus.subscribe()
    try:
        if graph_provider is not None:
            try:
                snap = graph_provider()
                if isinstance(snap, dict):
                    graph = dict(snap)
                    graph["type"] = "graph"
                    graph["seq"] = bus.allocate_seq()
                    graph["boot_id"] = boot_id
                    yield _sse("graph", graph, seq=graph["seq"])
            except Exception:  # noqa: BLE001
                pass

        # 5. live drain loop: pull frames from the bus, emit a ping every
        #    ping_interval, stop on the test hook or client disconnect.
        loop = asyncio.get_running_loop()
        last_ping = loop.time()
        empty_polls = 0
        while True:
            drained = bus.drain(sid)
            if drained:
                for frame in drained:
                    yield _frame_event(frame)
                empty_polls = 0
            else:
                empty_polls += 1
                if max_empty_polls is not None and empty_polls >= max_empty_polls:
                    return

            now = loop.time()
            if now - last_ping >= ping_interval:
                yield _sse("ping", {"type": "ping"})
                last_ping = now

            await asyncio.sleep(poll_interval)
    finally:
        bus.unsubscribe(sid)
