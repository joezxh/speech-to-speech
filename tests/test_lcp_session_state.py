"""Tests for the per-session LCP state machine (W1)."""

from __future__ import annotations

import threading

import pytest

from speech_to_speech.LLM.lcp_session_state import LcpSessionState


class FakeTokenizer:
    """Deterministic whitespace tokenizer mapping each word to an incrementing id."""

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[str] = []

    def encode(self, text: str):
        self.calls.append(text)
        if self.fail:
            raise RuntimeError("tokenizer boom")
        # Stable hash-free ids: ord of first char + length marker is enough for
        # prefix comparisons as long as identical words map identically.
        return [ord(ch) for ch in text]


def test_apply_hypothesis_updates_cumulative_state():
    state = LcpSessionState("sess-1")
    tok = FakeTokenizer()

    diff1 = state.apply_hypothesis("hello", tok)
    assert diff1 is not None
    assert diff1.kept_tokens == 0
    assert diff1.tail_tokens == 5

    diff2 = state.apply_hypothesis("hello world", tok)
    assert diff2 is not None
    assert diff2.lcp == 5  # "hello" prefix shared
    assert diff2.tail_tokens == 6  # " world"
    assert state.n_reused == 5
    assert state.n_decoded == 11
    assert state.last_diff is diff2
    assert state.session_id == "sess-1"


def test_apply_hypothesis_none_tokenizer_returns_none_and_keeps_state():
    state = LcpSessionState("s")
    assert state.apply_hypothesis("abc", None) is None
    assert state.prev_tokens == []
    assert state.n_decoded == 0


def test_encode_failure_returns_none_without_mutation():
    state = LcpSessionState("s")
    ok_tok = FakeTokenizer()
    assert state.apply_hypothesis("abc", ok_tok) is not None
    before = list(state.prev_tokens)
    before_version = state.version

    bad_tok = FakeTokenizer(fail=True)
    result = state.apply_hypothesis("whatever", bad_tok)
    assert result is None
    assert state.prev_tokens == before
    assert state.version == before_version
    assert state.n_decoded == 3


def test_invalidate_bumps_version_clears_prefix_and_keeps_totals():
    state = LcpSessionState("s")
    tok = FakeTokenizer()
    state.apply_hypothesis("hello", tok)
    old_prefix = state.prefix_id
    old_reused = state.n_reused
    old_decoded = state.n_decoded

    state.invalidate("compact_audio_history")

    assert state.version == 2
    assert state.prefix_id != old_prefix
    assert state.prev_tokens == []
    assert state.last_diff is None
    assert state.last_invalidate_reason == "compact_audio_history"
    # Cumulative lifetime counters are retained.
    assert state.n_reused == old_reused
    assert state.n_decoded == old_decoded


def test_snapshot_is_json_safe_and_complete():
    state = LcpSessionState("snap")
    state.apply_hypothesis("ab", FakeTokenizer())
    snap = state.snapshot()
    assert snap["session_id"] == "snap"
    assert snap["version"] == 1
    assert snap["prefix_id"].startswith("pfx_")
    assert snap["prev_tokens_len"] == 2
    assert snap["n_decoded"] == 2
    assert snap["last_diff"]["tail_tokens"] == 2
    assert snap["cumulative_hit_rate"] == 0.0
    assert "last_invalidate_reason" in snap


def test_default_session_id():
    assert LcpSessionState("").session_id == "default"
    assert LcpSessionState(None).session_id == "default"  # type: ignore[arg-type]


def test_concurrent_applies_are_thread_safe():
    state = LcpSessionState("mt")
    tok = FakeTokenizer()

    def worker(prefix: str) -> None:
        for i in range(50):
            state.apply_hypothesis(f"{prefix}-{i}", tok)
            if i % 7 == 0:
                state.invalidate("stress")

    threads = [threading.Thread(target=worker, args=(f"p{t}",)) for t in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)

    snap = state.snapshot()
    assert snap["version"] >= 1
    assert snap["n_reused"] + snap["n_decoded"] > 0
