"""Tests for the pure LCP token-diff helpers (W1)."""

from __future__ import annotations

from speech_to_speech.LLM.lcp_diff import LcpDiff, compute_lcp, diff_tokens


def test_compute_lcp_basic_prefix():
    assert compute_lcp([1, 2, 3, 4], [1, 2, 3, 9]) == 3
    assert compute_lcp([1, 2], [1, 2, 3, 4]) == 2
    assert compute_lcp([1, 2, 3], [1, 2, 3]) == 3


def test_compute_lcp_no_match_and_empty():
    assert compute_lcp([1, 2, 3], [9, 8, 7]) == 0
    assert compute_lcp([], [1, 2]) == 0
    assert compute_lcp([1, 2], []) == 0
    assert compute_lcp([], []) == 0


def test_compute_lcp_divergence_at_first_token():
    assert compute_lcp([5, 6], [7, 6]) == 0


def test_diff_tokens_fields_growth():
    diff = diff_tokens([1, 2, 3], [1, 2, 3, 4, 5])
    assert isinstance(diff, LcpDiff)
    assert diff.lcp == 3
    assert diff.kept_tokens == 3
    assert diff.tail_tokens == 2
    assert diff.fully_hit is False


def test_diff_tokens_revision_shortening_is_full_hit():
    # New hypothesis is a strict prefix of the previous one: zero new tokens.
    diff = diff_tokens([1, 2, 3, 4], [1, 2])
    assert diff.lcp == 2
    assert diff.kept_tokens == 2
    assert diff.tail_tokens == 0
    assert diff.fully_hit is True


def test_diff_tokens_identical_is_full_hit():
    diff = diff_tokens([10, 20], [10, 20])
    assert diff.lcp == 2
    assert diff.tail_tokens == 0
    assert diff.fully_hit is True


def test_diff_tokens_empty_new_is_safe_full_hit():
    diff = diff_tokens([1, 2], [])
    assert diff.lcp == 0
    assert diff.kept_tokens == 0
    assert diff.tail_tokens == 0
    assert diff.fully_hit is True
    assert diff.to_dict() == {
        "lcp": 0,
        "kept_tokens": 0,
        "tail_tokens": 0,
        "fully_hit": True,
    }
