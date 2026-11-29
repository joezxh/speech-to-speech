"""M5 observe pure layer: ClockAnchor / MetricBus / Sampler / collector (§6.1)."""

from __future__ import annotations

import threading
import time
from queue import Queue

from speech_to_speech.pipeline.observe.clock import ClockAnchor
from speech_to_speech.pipeline.observe.mirror import MetricBus
from speech_to_speech.pipeline.observe.sampler import (
    Sampler,
    collect_pool_stats,
)


# -- ClockAnchor --------------------------------------------------------------


class _FakeTime:
    def __init__(self, mono_start: float = 100.0, wall_start: float = 1_700_000_000.0):
        self._mono = mono_start
        self._wall = wall_start

    def perf_counter(self) -> float:
        return self._mono

    def time(self) -> float:
        return self._wall

    def advance(self, seconds: float) -> None:
        self._mono += seconds
        self._wall += seconds


def test_clock_anchor_wall_equals_anchor_plus_mono(monkeypatch):
    fake = _FakeTime()
    monkeypatch.setattr("speech_to_speech.pipeline.observe.clock.time", fake)
    anchor = ClockAnchor()
    fake.advance(0.250)
    mono, wall = anchor.now()
    assert mono == 250
    # wall = anchor_wall_ms (captured at t0) + mono_offset
    assert wall - mono == anchor.t0_wall_ms
    assert anchor.mono_to_wall(250) == wall


def test_clock_anchor_is_monotonic_non_decreasing():
    anchor = ClockAnchor()
    prev_mono, _ = anchor.now()
    for _ in range(100):
        mono, wall = anchor.now()
        assert mono >= prev_mono
        assert wall >= anchor.t0_wall_ms
        prev_mono = mono


# -- MetricBus ----------------------------------------------------------------


def test_bus_stamps_seq_and_boot_id():
    bus = MetricBus()
    sid, _ = bus.subscribe()
    s1 = bus.emit({"kind": "speech_started"}, category="turn")
    s2 = bus.emit({"kind": "speech_stopped"}, category="turn")
    assert s2 == s1 + 1 == bus.seq
    frames = bus.drain(sid)
    assert len(frames) == 2
    assert frames[0]["seq"] == s1 and frames[1]["seq"] == s2
    assert all(f["boot_id"] == bus.boot_id for f in frames)


def test_replay_buffer_bounded_and_ordered():
    bus = MetricBus(replay_buffer_size=512)
    for _ in range(600):
        bus.emit({"kind": "stt_final"}, category="turn")
    frames, gap = bus.replay_since(0)
    # Buffer wrapped: seqs 1..88 were evicted → reported as a gap; the most
    # recent 512 turns (89..600) survive in order.
    assert gap == (1, 88)
    assert len(frames) == 512
    assert frames[0]["seq"] == 89
    assert frames[-1]["seq"] == 600
    assert [f["seq"] for f in frames] == list(range(89, 601))


def test_replay_since_reports_gap_for_lost_range():
    bus = MetricBus(replay_buffer_size=512)
    for _ in range(1000):
        bus.emit({"kind": "stt_final"}, category="turn")
    # oldest retained seq = 489; client last saw seq 100 → gap (101, 488).
    frames, gap = bus.replay_since(100)
    assert gap == (101, 488)
    assert frames[0]["seq"] == 489 and frames[-1]["seq"] == 1000


def test_replay_since_future_seq_returns_nothing():
    bus = MetricBus(replay_buffer_size=512)
    bus.emit({"kind": "stt_final"}, category="turn")
    frames, gap = bus.replay_since(bus.seq + 10)
    assert frames == [] and gap is None


def test_subscriber_queue_backpressure_drops_oldest_and_counts():
    bus = MetricBus(per_subscriber_queue=3, replay_buffer_size=1024)
    sid, _ = bus.subscribe()
    for i in range(5):
        bus.emit({"kind": "turn", "i": i}, category="turn")
    # 5 emitted into a size-3 queue → 2 dropped, last 3 retained.
    assert bus.dropped["turn"] == 2
    frames = bus.drain(sid)
    assert [f["i"] for f in frames] == [2, 3, 4]
    # stats drops are counted separately from turn drops
    for _ in range(5):
        bus.emit({"type": "stats"}, category="stats")
    assert bus.dropped["stats"] == 2


def test_unsubscribe_stops_delivery():
    bus = MetricBus()
    sid, _ = bus.subscribe()
    bus.emit({"kind": "x"}, category="turn")
    bus.unsubscribe(sid)
    bus.emit({"kind": "y"}, category="turn")
    assert bus.drain(sid) == []


def test_bus_is_thread_safe_under_concurrent_emit():
    bus = MetricBus()
    errors: list[Exception] = []

    def worker(category: str) -> None:
        try:
            for _ in range(2000):
                bus.emit({"kind": category}, category=category)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [
        threading.Thread(target=worker, args=(c,))
        for c in ("turn", "stats", "session")
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert bus.seq == 6000


# -- Sampler ------------------------------------------------------------------


class _FakeCollector:
    def __init__(self, payload: dict | None = None, fail_once: bool = False,
                 returns_none: bool = False):
        self.payload = payload if payload is not None else {"units": []}
        self.fail_once = fail_once
        self.returns_none = returns_none
        self.calls = 0

    def __call__(self) -> dict | None:
        self.calls += 1
        if self.fail_once and self.calls == 1:
            raise RuntimeError("boom")
        if self.returns_none:
            return None
        return self.payload


def test_sampler_emits_stats_frame_on_each_tick():
    bus = MetricBus()
    sid, _ = bus.subscribe()
    collector = _FakeCollector()
    sampler = Sampler(bus, collector, interval_s=0.05)
    sampler.start()
    time.sleep(0.18)
    sampler.stop()
    assert collector.calls >= 2
    frames = bus.drain(sid)
    assert len(frames) >= 2
    assert all(f["type"] == "stats" for f in frames)


def test_sampler_stats_frame_has_timestamps_and_type():
    bus = MetricBus()
    sid, _ = bus.subscribe()
    collector = _FakeCollector()
    sampler = Sampler(bus, collector, interval_s=0.05)
    sampler.start()
    time.sleep(0.12)
    sampler.stop()
    frames = bus.drain(sid)
    assert len(frames) >= 1
    for f in frames:
        assert f["type"] == "stats"
        assert isinstance(f["ts_mono_ms"], int)
        assert isinstance(f["ts_wall_ms"], int)
        assert f["ts_wall_ms"] - f["ts_mono_ms"] == sampler.clock.t0_wall_ms


def test_sampler_none_payload_skips_emit():
    bus = MetricBus()
    sid, _ = bus.subscribe()
    collector = _FakeCollector(returns_none=True)
    sampler = Sampler(bus, collector, interval_s=0.05)
    sampler.start()
    time.sleep(0.12)
    sampler.stop()
    assert collector.calls >= 1
    assert bus.drain(sid) == []


def test_sampler_survives_collector_exception():
    bus = MetricBus()
    sid, _ = bus.subscribe()
    collector = _FakeCollector(fail_once=True)
    sampler = Sampler(bus, collector, interval_s=0.05)
    sampler.start()
    time.sleep(0.18)
    sampler.stop()
    assert collector.calls >= 2
    assert bus.drain(sid)  # later successful ticks still produced frames


# -- collect_pool_stats (real collector, fake handlers) -----------------------


class _FakeTimingRing:
    def __init__(self, samples):
        self._s = samples

    def snapshot(self):
        return list(self._s)

    def last(self):
        return self._s[-1] if self._s else None

    def p50(self):
        return self._s[len(self._s) // 2] if self._s else None

    def p95(self):
        return self._s[-1] if self._s else None


class _FakeHandler:
    def __init__(self, node_id, q_in=0, q_out=0, timings=None,
                 err=0, drops=0, degraded=False):
        self.node_id = node_id
        self.queue_in = Queue(maxsize=10)
        self.queue_out = Queue(maxsize=10)
        for _ in range(q_in):
            self.queue_in.put(None)
        for _ in range(q_out):
            self.queue_out.put(None)
        self.timings = timings
        self.node_error_count = err
        self.drop_stale_count = drops
        self.degraded = degraded


class _FakeUnit:
    def __init__(self, handlers):
        self.handlers = handlers


def test_collect_pool_stats_reads_handler_snapshots():
    h = _FakeHandler(
        "vad", q_in=3, q_out=1,
        timings=_FakeTimingRing([0.01, 0.02, 0.03]),
        err=1, drops=4,
    )
    no_id = _FakeHandler(None)  # should be skipped
    degraded = _FakeHandler("stt", timings=_FakeTimingRing([]), degraded=True)
    pool = [_FakeUnit([h, no_id]), _FakeUnit([degraded])]

    out = collect_pool_stats(pool)
    assert out["type"] == "stats"
    assert out["state"] == "degraded"
    assert len(out["units"]) == 2
    u0 = out["units"][0]
    assert u0["unit"] == 0 and u0["state"] == "running"
    n0 = u0["nodes"][0]
    assert n0["id"] == "vad"
    assert n0["q_in"] == 3 and n0["q_out"] == 1
    assert n0["last_s"] == 0.03 and n0["n"] == 3
    assert n0["err"] == 1 and n0["drops"] == 4
    assert n0["state"] == "running"
    # handler without node_id is skipped
    assert len(u0["nodes"]) == 1
    # degraded handler propagates to unit + overall state
    assert out["units"][1]["nodes"][0]["state"] == "degraded"


def test_collect_pool_stats_empty_pool():
    out = collect_pool_stats([])
    assert out == {"type": "stats", "units": [], "state": "running"}
