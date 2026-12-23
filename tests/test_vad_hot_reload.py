"""VADHandler.apply_config_update 热更钩子测试。

不构造完整 handler（依赖 silero 模型），用 __new__ 跳过 __init__、手工布置
属性，验证白名单 / 越界拒绝 / 派生字段重算 / iterator 双写。
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from speech_to_speech.VAD.vad_handler import VADHandler


@pytest.fixture
def handler() -> VADHandler:
    h = VADHandler.__new__(VADHandler)
    h.sample_rate = 16000
    h.iterator = MagicMock()
    h.iterator.threshold = 0.5
    h.iterator.min_silence_samples = 11200  # 700ms @16k
    h._configured_threshold = 0.5
    h._configured_min_silence_samples = 11200
    h.min_speech_ms = 250
    h.min_speech_continuation_ms = 192
    h.short_segment_merge_ms = 200
    h.speculative_reopen_ms = 250
    h.unanswered_reopen_ms = 250
    return h


def test_whitelist_and_setattr(handler):
    applied, failed = handler.apply_config_update({"thresh": 0.6, "min_silence_ms": 500})
    assert applied == ["thresh", "min_silence_ms"]
    assert failed == []
    assert handler.iterator.threshold == 0.6
    assert handler._configured_threshold == 0.6  # session-end 恢复基准同步
    assert handler.iterator.min_silence_samples == 16000 * 500 / 1000
    assert handler._configured_min_silence_samples == 8000


def test_derived_fields_recomputed(handler):
    applied, _ = handler.apply_config_update({"min_speech_ms": 100})
    assert "min_speech_ms" in applied
    # min_speech_continuation_ms 不得大于新的 min_speech_ms（setup 派生语义）
    assert handler.min_speech_continuation_ms <= handler.min_speech_ms

    applied, _ = handler.apply_config_update({"speculative_reopen_ms": 400})
    # unanswered_reopen_ms 不允许低于 speculative_reopen_ms
    assert handler.unanswered_reopen_ms >= handler.speculative_reopen_ms


def test_out_of_range_rejected(handler):
    applied, failed = handler.apply_config_update({"thresh": 5.0})
    assert applied == []
    assert failed == ["thresh"]
    assert handler.iterator.threshold == 0.5  # 原值未被破坏


def test_unknown_and_non_applicable_rejected(handler):
    applied, failed = handler.apply_config_update({"not_a_field": 1, "smart_turn": True})
    assert applied == []
    assert sorted(failed) == ["not_a_field", "smart_turn"]


def test_bad_field_does_not_block_good_ones(handler):
    applied, failed = handler.apply_config_update({"thresh": 9.9, "min_speech_ms": 150})
    assert applied == ["min_speech_ms"]
    assert failed == ["thresh"]
    assert handler.min_speech_ms == 150
    assert handler.iterator.threshold == 0.5
