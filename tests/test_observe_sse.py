"""M5 §6.2: SSE protocol generator (pure, no HTTP) — frame sequence / replay /
cross-boot gap / live drain / ping."""

from __future__ import annotations

import asyncio
import json
import threading
import time

from speech_to_speech.pipeline.observe.mirror import MetricBus
from speech_to_speech.pipeline.observe.sse import metrics_event_stream


def _parse(raw: bytes) -> list[dict]:
    events: list[dict] = []
    for block in raw.decode("utf-8").split("\n\n"):
        block = block.strip()
        if not block:
            continue
        ev: dict = {}
        for line in block.split("\n"):
            if line.startswith("event:"):
                ev["event"] = line[len("event:"):].strip()
            elif line.startswith("id:"):
                ev["id"] = int(line[len("id:"):].strip())
            elif line.startswith("data:"):
                ev["data"] = json.loads(line[len("data:"):].strip())
        events.append(ev)
    return events


async def _collect(gen):
    chunks = []
    async for chunk in gen:
        chunks.append(chunk)
    return b"".join(chunks)


def _graph(spec_hash="deadbeef"):
    return lambda: {"spec_hash": spec_hash, "schema_version": 2,
                    "nodes": [], "edges": [], "expected_divergence": False}


def test_hello_is_first_with_capability_fields():
    bus = MetricBus(replay_buffer_size=512)
    gen = metrics_event_stream(
        bus, _graph(), 0,
        engine_version="1.1.0", instance_id="inst-1", boot_id="boot-x",
        poll_interval=0.01, max_empty_polls=2,
    )
    events = _parse(asyncio.run(_collect(gen)))
    assert events[0]["event"] == "hello"
    d = events[0]["data"]
    assert d["protocol"] == 1
    assert d["engine_version"] == "1.1.0"
    assert d["instance_id"] == "inst-1"
    assert d["boot_id"] == "boot-x"
    assert d["spec_hash"] == "deadbeef"
    assert d["replay_buffer"] == 512
    # hello carries no seq / id
    assert "id" not in events[0]


def test_replay_turns_then_graph_monotonic_seq():
    bus = MetricBus()
    for _ in range(3):
        bus.emit({"type": "turn", "kind": "stt_final"}, category="turn")
    gen = metrics_event_stream(
        bus, _graph("h1"), 0,
        engine_version="1.1.0", instance_id=None, boot_id=bus.boot_id,
        poll_interval=0.01, max_empty_polls=2,
    )
    events = _parse(asyncio.run(_collect(gen)))
    names = [e["event"] for e in events]
    # hello, then 3 replay turns, then graph (then loop ends)
    assert names[0] == "hello"
    assert names[1:4] == ["turn", "turn", "turn"]
    assert "graph" in names
    # seqs are monotonic and unique: turns 1,2,3 and graph = 4
    seqs = [e["id"] for e in events if "id" in e]
    assert seqs == sorted(seqs)
    assert len(seqs) == len(set(seqs))
    graph_ev = next(e for e in events if e["event"] == "graph")
    assert graph_ev["data"]["type"] == "graph"
    assert graph_ev["data"]["seq"] == 4


def test_cross_boot_last_seq_emits_gap_and_resets():
    bus = MetricBus()
    for _ in range(5):
        bus.emit({"type": "turn", "kind": "x"}, category="turn")
    # client claims last_seq=100 from a previous (higher) boot → cross-boot
    gen = metrics_event_stream(
        bus, _graph(), 100,
        engine_version="1.1.0", instance_id=None, boot_id=bus.boot_id,
        poll_interval=0.01, max_empty_polls=2,
    )
    events = _parse(asyncio.run(_collect(gen)))
    names = [e["event"] for e in events]
    assert names[0] == "hello"
    assert names[1] == "gap"
    gap = events[1]["data"]
    assert gap["from_seq"] == 1 and gap["to_seq"] == 100
    # after reset to 0, the 5 buffered turns replay
    turn_count = sum(1 for e in events if e["event"] == "turn")
    assert turn_count == 5


def test_buffer_wrap_replay_reports_gap():
    bus = MetricBus(replay_buffer_size=512)
    for _ in range(600):
        bus.emit({"type": "turn", "kind": "stt_final"}, category="turn")
    gen = metrics_event_stream(
        bus, _graph(), 0,
        engine_version="1.1.0", instance_id=None, boot_id=bus.boot_id,
        poll_interval=0.01, max_empty_polls=2,
    )
    events = _parse(asyncio.run(_collect(gen)))
    names = [e["event"] for e in events]
    assert names[0] == "hello"
    assert names[1] == "gap"
    assert events[1]["data"]["from_seq"] == 1
    assert events[1]["data"]["to_seq"] == 88
    turns = [e for e in events if e["event"] == "turn"]
    assert len(turns) == 512
    assert turns[0]["id"] == 89 and turns[-1]["id"] == 600


def test_live_frame_delivered_after_subscribe():
    bus = MetricBus()

    def emit_later():
        time.sleep(0.05)
        bus.emit({"type": "turn", "kind": "speech_started", "conn_id": "c1"},
                 category="turn")

    t = threading.Thread(target=emit_later)
    t.start()
    gen = metrics_event_stream(
        bus, _graph(), 0,
        engine_version="1.1.0", instance_id=None, boot_id=bus.boot_id,
        poll_interval=0.01, max_empty_polls=60,
    )
    events = _parse(asyncio.run(_collect(gen)))
    t.join()
    live = [e for e in events if e["event"] == "turn"
            and e["data"].get("kind") == "speech_started"]
    assert len(live) == 1
    assert live[0]["data"]["conn_id"] == "c1"
    # graph consumed seq 1 (allocate_seq); the live turn is seq 2 — proving the
    # two seq authorities never collide.
    assert live[0]["id"] == 2


def test_ping_emitted_on_idle_interval():
    bus = MetricBus()
    gen = metrics_event_stream(
        bus, _graph(), 0,
        engine_version="1.1.0", instance_id=None, boot_id=bus.boot_id,
        ping_interval=0.02, poll_interval=0.005, max_empty_polls=20,
    )
    events = _parse(asyncio.run(_collect(gen)))
    assert any(e["event"] == "ping" for e in events)
    assert all(e["data"]["type"] == "ping" for e in events if e["event"] == "ping")


def test_graph_provider_none_omits_graph_and_spec_hash():
    bus = MetricBus()
    gen = metrics_event_stream(
        bus, None, 0,
        engine_version="1.1.0", instance_id=None, boot_id="b",
        poll_interval=0.01, max_empty_polls=2,
    )
    events = _parse(asyncio.run(_collect(gen)))
    assert not any(e["event"] == "graph" for e in events)
    assert events[0]["data"]["spec_hash"] is None


def test_unsubscribes_on_generator_exit():
    bus = MetricBus()
    gen = metrics_event_stream(
        bus, _graph(), 0,
        engine_version="1.1.0", instance_id=None, boot_id="b",
        poll_interval=0.01, max_empty_polls=1,
    )
    asyncio.run(_collect(gen))
    assert bus._subscribers == {}  # noqa: SLF001 — test seam
