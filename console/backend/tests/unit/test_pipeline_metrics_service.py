"""M5 Task E: PipelineMetricsHub — SSE ingest, fan-out, archive, reconnect."""

from __future__ import annotations

import asyncio
import json

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import PipelineTurnEvent
from app.services import pipeline_metrics_service as pms
from app.services.pipeline_metrics_service import PipelineMetricsHub


def _sse_lines(frame: dict) -> list[str]:
    lines = [f"event: {frame['type']}"]
    if frame.get("seq") is not None:
        lines.append(f"id: {frame['seq']}")
    lines.append("data: " + json.dumps(frame))
    lines.append("")
    return lines


def _memory_session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


@pytest.fixture(autouse=True)
def _fast_reconnect():
    old = pms.RECONNECT_BASE_S
    pms.RECONNECT_BASE_S = 0.001
    yield
    pms.RECONNECT_BASE_S = old


def _make_opener(runs):
    """runs: list of (list[str] lines) consumed one per open() call."""
    calls: list[tuple[str, int]] = []
    remaining = list(runs)

    async def opener(instance_id: str, last_seq: int):
        calls.append((instance_id, last_seq))
        if not remaining:
            return
        for line in remaining.pop(0):
            yield line

    return opener, calls


def test_parse_sse_extracts_event_data_and_id():
    lines = _sse_lines({"type": "turn", "kind": "speech_started", "seq": 7, "conn_id": "c"})

    async def gen():
        for l in lines:
            yield l

    async def run():
        frames = [f async for f in PipelineMetricsHub._parse_sse(gen())]
        return frames

    frames = asyncio.run(run())
    assert len(frames) == 1
    assert frames[0]["type"] == "turn"
    assert frames[0]["kind"] == "speech_started"
    assert frames[0]["seq"] == 7


def test_fanout_reaches_all_subscribers():
    run_lines = (
        _sse_lines({"type": "turn", "kind": "speech_started", "seq": 1, "conn_id": "c"})
        + _sse_lines({"type": "stats", "seq": 2})
    )
    opener, _ = _make_opener([run_lines])
    sf = _memory_session_factory()

    async def run():
        hub = PipelineMetricsHub(stream_opener=opener, session_factory=sf)
        q1, sid1 = await hub.subscribe("inst")
        q2, sid2 = await hub.subscribe("inst")
        await asyncio.sleep(0.15)
        out1 = [q1.get_nowait() for _ in range(q1.qsize())]
        out2 = [q2.get_nowait() for _ in range(q2.qsize())]
        await hub.shutdown()
        return out1, out2

    out1, out2 = asyncio.run(run())
    kinds1 = {f.get("kind") or f.get("type") for f in out1}
    assert "speech_started" in kinds1 and "stats" in kinds1
    assert len(out1) == len(out2)


def test_backpressure_drops_stats_before_turn():
    run_lines = (
        _sse_lines({"type": "stats", "seq": 1, "n": "new_stats"})
        + _sse_lines({"type": "turn", "kind": "speech_started", "seq": 2, "n": "new_turn"})
    )
    opener, _ = _make_opener([run_lines])
    sf = _memory_session_factory()

    async def run():
        hub = PipelineMetricsHub(stream_opener=opener, session_factory=sf)
        q, sid = await hub.subscribe("inst")
        # pre-fill the queue to capacity with old markers
        for _ in range(pms.BROWSER_QUEUE_MAXSIZE):
            q.put_nowait({"type": "stats", "n": "old"})
        await asyncio.sleep(0.15)
        drained = [q.get_nowait() for _ in range(q.qsize())]
        await hub.shutdown()
        return drained

    drained = asyncio.run(run())
    # queue stays bounded at capacity
    assert len(drained) == pms.BROWSER_QUEUE_MAXSIZE
    # the new turn evicted an old frame; the new stats was dropped outright
    assert any(f.get("n") == "new_turn" for f in drained)
    assert not any(f.get("n") == "new_stats" for f in drained)


def test_only_turn_frames_are_archived():
    run_lines = (
        _sse_lines({"type": "turn", "kind": "speech_started", "seq": 1, "conn_id": "c",
                    "turn_id": "t", "node_id": "vad"})
        + _sse_lines({"type": "stats", "seq": 2})
        + _sse_lines({"type": "graph", "seq": 3})
    )
    opener, _ = _make_opener([run_lines])
    sf = _memory_session_factory()

    async def run():
        hub = PipelineMetricsHub(stream_opener=opener, session_factory=sf)
        await hub.subscribe("inst")
        await asyncio.sleep(0.2)
        await hub.shutdown()
        with sf() as s:
            return list(s.scalars(select(PipelineTurnEvent).order_by(PipelineTurnEvent.seq)))

    rows = asyncio.run(run())
    assert len(rows) == 1
    assert rows[0].kind == "speech_started"
    assert rows[0].instance_id == "inst"
    assert rows[0].conn_id == "c"
    assert rows[0].turn_id == "t"
    assert rows[0].node_id == "vad"
    assert rows[0].seq == 1


def test_reconnect_resumes_with_last_seq():
    run1 = _sse_lines({"type": "turn", "kind": "x", "seq": 5, "conn_id": "c"})
    run2 = _sse_lines({"type": "turn", "kind": "y", "seq": 6, "conn_id": "c"})
    opener, calls = _make_opener([run1, run2])
    sf = _memory_session_factory()

    async def run():
        hub = PipelineMetricsHub(stream_opener=opener, session_factory=sf)
        q, sid = await hub.subscribe("inst")
        await asyncio.sleep(0.2)
        await hub.shutdown()
        return calls, [q.get_nowait() for _ in range(q.qsize())]

    calls, drained = asyncio.run(run())
    assert calls[0] == ("inst", 0)
    # after consuming seq 5, the reconnect must send Last-Event-ID >= 5
    assert any(last >= 5 for _, last in calls)
    seqs = {f.get("seq") for f in drained}
    assert 5 in seqs


def test_gap_frame_is_forwarded():
    run_lines = _sse_lines({"type": "gap", "from_seq": 1, "to_seq": 4, "seq": 10})
    opener, _ = _make_opener([run_lines])
    sf = _memory_session_factory()

    async def run():
        hub = PipelineMetricsHub(stream_opener=opener, session_factory=sf)
        q, sid = await hub.subscribe("inst")
        await asyncio.sleep(0.15)
        out = [q.get_nowait() for _ in range(q.qsize())]
        await hub.shutdown()
        return out

    out = asyncio.run(run())
    assert any(f.get("type") == "gap" and f.get("to_seq") == 4 for f in out)


def test_unsubscribe_stops_the_feed():
    calls: list[tuple[str, int]] = []

    async def opener(instance_id, last_seq):
        calls.append((instance_id, last_seq))
        yield ""  # mark as async generator so the body executes
        # block forever until the feed task is cancelled on unsubscribe
        await asyncio.Event().wait()

    async def run():
        hub = PipelineMetricsHub(stream_opener=opener, session_factory=_memory_session_factory())
        q, sid = await hub.subscribe("inst")
        await asyncio.sleep(0.05)
        await hub.unsubscribe("inst", sid)
        await asyncio.sleep(0.1)
        # a stopped feed must not reopen
        return len(calls)

    n = asyncio.run(run())
    assert n == 1
