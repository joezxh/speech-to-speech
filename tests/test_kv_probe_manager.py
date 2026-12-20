"""Tests for the KVProbeManager observer/coordinator (W3).

Uses an in-memory FakeBridge and private ring/broker instances: no network,
no GPU, no real DuplexKit server.
"""

from __future__ import annotations

import queue

import pytest

from speech_to_speech.pipeline.kv_probe_manager import (
    KVProbeManager,
    get_manager,
)
from speech_to_speech.pipeline.kv_probe_observability import ProbeBroker, RingBuffer, summarize


class FakeBridge:
    def __init__(self, response: dict | None = None, raise_exc: Exception | None = None) -> None:
        self.calls: list[dict] = []
        self.closed = False
        self._response = response or {
            "probed": True,
            "p_w": 0.05,
            "p_b": 0.90,
            "p_s": 0.03,
            "p_i": 0.02,
            "bc_text": "嗯",
            "step_ms": 12.0,
        }
        self._raise_exc = raise_exc

    def push_probe(self, **kwargs):
        self.calls.append(kwargs)
        if self._raise_exc is not None:
            raise self._raise_exc
        return dict(self._response)

    def close(self):
        self.closed = True


def make_manager(config: dict | None = None, bridge: FakeBridge | None = None) -> KVProbeManager:
    cfg = {
        "enable_streaming_kv_probe": True,
        "kv_probe_throttle_ms": 0,
        "kv_probe_min_interval_ms": 0,
        "kv_probe_ring_size": 200,
        "kv_probe_bridge_url": "http://bridge.test:8080",
        "kv_probe_bridge_timeout_ms": 500,
        "kv_backchannel_threshold": 0.92,
    }
    if config:
        cfg.update(config)
    return KVProbeManager(
        cfg,
        bridge_client=bridge or FakeBridge(),
        ring=RingBuffer(200),
        broker=ProbeBroker(),
    )


@pytest.fixture(autouse=True)
def _clear_process_manager():
    yield
    manager = get_manager()
    if manager is not None:
        manager.stop()


def test_unstarted_manager_drops_callbacks_until_start():
    bridge = FakeBridge()
    manager = make_manager(bridge=bridge)
    # Constructed but not started: observer entry points are safe no-ops.
    assert manager.on_partial_transcription("你好", session_id="s1") is None
    assert bridge.calls == []

    manager.start()
    event = manager.on_partial_transcription("你好", session_id="s1")
    assert event is not None
    assert event["type"] == "kv_probe"
    assert event["event_type"] == "partial_probe"
    assert event["session_id"] == "s1"
    assert len(bridge.calls) == 1
    manager.stop()


def test_throttle_drops_too_frequent_partials():
    bridge = FakeBridge()
    manager = make_manager(
        bridge=bridge,
        config={"kv_probe_throttle_ms": 1000, "kv_probe_min_interval_ms": 0},
    )
    manager.start()

    first = manager.on_partial_transcription("今天", session_id="th")
    second = manager.on_partial_transcription("今天天气", session_id="th")
    assert first is not None
    assert second is None  # dropped by throttle, latest text stored as pending
    assert len(bridge.calls) == 1

    # Final transcription bypasses the partial throttle.
    final = manager.on_transcription_completed("今天天气很好", session_id="th")
    assert final is not None
    assert final["event_type"] == "final_probe"
    assert len(bridge.calls) == 2
    manager.stop()


def test_session_isolation_and_per_session_lcp():
    bridge = FakeBridge()
    manager = make_manager(bridge=bridge)
    manager.start()

    manager.on_partial_transcription("aaaa", session_id="A")
    manager.on_partial_transcription("bbbbbb", session_id="B")
    manager.on_partial_transcription("aaaa", session_id="A")  # identical -> full hit

    snap = manager.snapshot()
    assert {s["session_id"] for s in snap["sessions"]} == {"A", "B"}

    events_a = manager.ring.events(session_id="A")
    events_b = manager.ring.events(session_id="B")
    assert len(events_a) == 2
    assert len(events_b) == 1
    assert all(e["session_id"] == "A" for e in events_a)

    last_a = events_a[-1]
    assert last_a["lcp"]["kept_tokens"] == 4
    assert last_a["lcp"]["tail_tokens"] == 0
    assert last_a["lcp"]["fully_hit"] is True
    manager.stop()


def test_lcp_hit_rate_in_stats():
    manager = make_manager()
    manager.start()
    manager.on_partial_transcription("hello world", session_id="lcp")
    manager.on_partial_transcription("hello world!", session_id="lcp")

    snap = manager.snapshot(session_id="lcp")
    stats = snap["stats"]
    # Second hypothesis keeps 11 chars and adds 1 -> 11/12.
    assert stats["lcp_kept_tokens"] >= 11
    assert 0.0 < stats["lcp_hit_rate"] <= 1.0
    assert stats["count"] == 2
    assert stats["by_event_type"]["partial_probe"] == 2
    assert stats["probe_ms_p50"] is not None
    assert stats["probe_ms_p95"] is not None
    manager.stop()


def test_bridge_exception_becomes_error_event_never_raises():
    bridge = FakeBridge(raise_exc=RuntimeError("bridge down"))
    manager = make_manager(bridge=bridge)
    manager.start()

    event = manager.on_partial_transcription("测试", session_id="err")
    assert event is not None
    assert event["event_type"] == "error"
    assert event["decision"] == "error"
    assert event["bridge"]["status"] == "error"
    assert event["bridge"]["error_type"] == "RuntimeError"
    assert "bridge down" in event["bridge"]["message"]

    snap = manager.snapshot(session_id="err")
    assert snap["stats"]["error_count"] == 1
    # Error event was still fanned out to the broker.
    q = manager.broker.subscribe()
    manager.on_partial_transcription("再来", session_id="err")
    got = q.get_nowait()
    assert got["event_type"] == "error"
    manager.stop()


def test_apply_config_update_whitelist_validation_and_lifecycle():
    manager = make_manager()
    # Start disabled at the manager level to exercise False->True transition.
    manager.config["enable_streaming_kv_probe"] = False
    assert get_manager() is None

    result = manager.apply_config_update(
        {
            "kv_probe_throttle_ms": 320,
            "kv_backchannel_threshold": 0.8,
            "enable_streaming_kv_probe": True,
            "not_a_real_field": 1,
        }
    )
    assert "kv_probe_throttle_ms" in result["applied"]
    assert "kv_backchannel_threshold" in result["applied"]
    assert "enable_streaming_kv_probe" in result["applied"]
    assert result["failed"] == [{"field": "not_a_real_field", "reason": "unknown_field"}]
    assert manager.started is True
    assert get_manager() is manager
    assert manager.config["kv_probe_throttle_ms"] == 320

    bad = manager.apply_config_update({"kv_backchannel_threshold": 5.0, "kv_probe_ring_size": 0})
    fields_failed = {item["field"] for item in bad["failed"]}
    assert "kv_backchannel_threshold" in fields_failed
    assert "kv_probe_ring_size" in fields_failed
    assert manager.config["kv_backchannel_threshold"] == 0.8

    off = manager.apply_config_update({"enable_streaming_kv_probe": False})
    assert "enable_streaming_kv_probe" in off["applied"]
    assert manager.started is False
    assert get_manager() is None
    manager.stop()


def test_snapshot_contract_and_controls_turn_always_inactive():
    manager = make_manager()
    manager.start()
    manager.on_partial_transcription("快照", session_id="snap")

    snap = manager.snapshot(limit=10)
    assert set(snap.keys()) == {
        "enabled",
        "controls_turn_active",
        "config",
        "stats",
        "events",
        "sessions",
    }
    assert snap["enabled"] is True
    assert snap["controls_turn_active"] is False  # Phase 2 field
    assert snap["events"] and snap["events"][0]["type"] == "kv_probe"
    # All 14 D6 fields are present in the config block.
    expected = {
        "enable_streaming_kv_probe",
        "kv_probe_bridge_url",
        "kv_probe_bridge_timeout_ms",
        "kv_probe_throttle_ms",
        "kv_probe_min_interval_ms",
        "kv_probe_enable_audio",
        "kv_probe_overlap_enabled",
        "kv_probe_controls_turn",
        "kv_probe_prefetch_hint",
        "kv_lcp_enabled",
        "kv_lcp_suffix_only",
        "kv_lcp_allowed_hosts",
        "kv_backchannel_threshold",
        "kv_probe_ring_size",
    }
    assert expected <= set(snap["config"].keys())
    # No secret-shaped keys leak.
    assert not any("api_key" in k or "token" in k for k in snap["config"])
    manager.stop()


def test_history_invalidation_emits_event_and_bumps_version():
    manager = make_manager()
    manager.start()
    manager.on_partial_transcription("一些前缀文本", session_id="h")
    before = manager.snapshot(session_id="h")["sessions"][0]["version"]

    event = manager.on_history_invalidated("compact_audio_history", session_id="h")
    assert event["event_type"] == "lcp_invalidate"
    assert event["lcp"]["reason"] == "compact_audio_history"

    after = manager.snapshot(session_id="h")["sessions"][0]
    assert after["version"] == before + 1
    assert after["prev_tokens_len"] == 0
    manager.stop()


def test_speech_lifecycle_and_turn_cancel_are_local_decisions():
    bridge = FakeBridge()
    manager = make_manager(bridge=bridge)
    manager.start()

    started = manager.on_speech_started(session_id="v")
    stopped = manager.on_speech_stopped(session_id="v")
    cancelled = manager.on_turn_cancel("user_barge_in", session_id="v")

    assert started["event_type"] == "decision" and started["decision"] == "speech_started"
    assert stopped["decision"] == "speech_stopped"
    assert cancelled["decision"] == "turn_cancel"
    # Phase 1 read-only: lifecycle events must not hit the bridge.
    assert bridge.calls == []
    manager.stop()


def test_broker_subscriber_receives_events_and_unsubscribes():
    manager = make_manager()
    q = manager.broker.subscribe()
    assert isinstance(q, queue.Queue)
    manager.start()
    manager.on_partial_transcription("广播", session_id="pub")
    event = q.get(timeout=1)
    assert event["session_id"] == "pub"

    manager.broker.unsubscribe(q)
    manager.on_partial_transcription("不再接收", session_id="pub")
    assert q.empty()
    manager.stop()


def test_summarize_empty_and_percentiles():
    stats = summarize([])
    assert stats["count"] == 0
    assert stats["lcp_hit_rate"] is None
    assert stats["probe_ms_p50"] is None
    assert stats["probe_ms_p95"] is None
    assert stats["error_count"] == 0

    events = [
        {"event_type": "partial_probe", "probe_ms": 10.0,
         "lcp": {"kept_tokens": 8, "tail_tokens": 2},
         "decision": "W", "probabilities": {"W": 0.8}},
        {"event_type": "error", "probe_ms": 30.0},
    ]
    stats = summarize(events)
    assert stats["count"] == 2
    assert stats["by_event_type"] == {"partial_probe": 1, "error": 1}
    assert stats["lcp_hit_rate"] == pytest.approx(0.8)
    assert stats["error_count"] == 1
    assert stats["last_decision"] == "W"
    assert stats["last_probabilities"] == {"W": 0.8}
