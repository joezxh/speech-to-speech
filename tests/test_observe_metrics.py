"""TimingRing: bounded per-handler timing buffer (design §6.1, M0)."""

from __future__ import annotations

from speech_to_speech.pipeline.observe.metrics import TimingRing


def test_bounded_capacity_drops_oldest():
    ring = TimingRing(capacity=4)
    for i in range(6):
        ring.record(float(i), ts_mono_s=float(i))
    snap = ring.snapshot()
    assert len(snap) == 4
    assert [d for d, _ in snap] == [2.0, 3.0, 4.0, 5.0]


def test_last_and_empty():
    ring = TimingRing()
    assert ring.last() is None
    assert ring.p50() is None and ring.p95() is None
    ring.record(0.3, ts_mono_s=1.0)
    assert ring.last() == 0.3


def test_percentiles_nearest_rank():
    ring = TimingRing()
    for i in range(1, 101):
        ring.record(float(i), ts_mono_s=float(i))
    assert ring.p50() == 50.0
    assert ring.p95() == 95.0


def test_wrapped_ring_boundaries_do_not_raise():
    # Review Focus 5: last_time consumers must survive empty and wrapped rings.
    ring = TimingRing(capacity=4)
    for i in range(10):
        ring.record(float(i), ts_mono_s=float(i))
    assert ring.last() == 9.0
    assert ring.p50() is not None
    assert ring.p95() is not None
