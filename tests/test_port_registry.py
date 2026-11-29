"""PortRegistry: named queues and role lookup (design §7.1, M0)."""

from __future__ import annotations

from queue import Queue

import pytest

from speech_to_speech.pipeline.ports import PortRegistry


def test_queue_register_and_lookup():
    ports = PortRegistry()
    q = Queue()
    ports.register_queue("spoken_prompt", q)
    assert ports.queue("spoken_prompt") is q


def test_duplicate_queue_name_rejected():
    ports = PortRegistry()
    ports.register_queue("text_prompt", Queue())
    with pytest.raises(ValueError):
        ports.register_queue("text_prompt", Queue())


def test_missing_queue_raises_keyerror():
    with pytest.raises(KeyError):
        PortRegistry().queue("lm_processed")


def test_role_register_replace_lookup():
    ports = PortRegistry()
    old, new = object(), object()
    ports.register_role("stt", old)
    assert ports.handler("stt") is old
    ports.replace_role("stt", new)
    assert ports.handler("stt") is new
    assert ports.roles() == {"stt": new}


def test_replace_unknown_role_raises():
    with pytest.raises(KeyError):
        PortRegistry().replace_role("tts", object())


def test_unit_by_role_delegates_to_ports():
    from speech_to_speech.api.openai_realtime.pipeline_unit import PipelineUnit

    # model_construct does not fill field defaults; pass ports explicitly.
    unit = PipelineUnit.model_construct(index=0, handlers=[], ports=PortRegistry())
    sentinel = object()
    unit.ports.register_role("stt", sentinel)
    assert unit.by_role("stt") is sentinel
