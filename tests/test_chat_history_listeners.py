"""W5 tests for Chat history-mutation listeners used by the KV probe manager."""

from __future__ import annotations

import pytest

from speech_to_speech.LLM.chat import Chat


@pytest.fixture
def chat():
    instance = Chat(3)
    yield instance
    instance.close()


def test_rollback_none_key_does_not_notify(chat):
    calls: list[tuple[str, dict | None]] = []
    chat.add_history_listener(lambda reason, detail: calls.append((reason, detail)))

    chat.rollback_provisional_generation(None)

    assert calls == []


def test_rollback_notifies_after_completed_call(chat):
    calls: list[tuple[str, dict | None]] = []
    chat.add_history_listener(lambda reason, detail: calls.append((reason, detail)))

    chat.rollback_provisional_generation("resp_missing_tracked")

    assert len(calls) == 1
    reason, detail = calls[0]
    assert reason == "rollback_provisional_generation"
    assert detail == {"response_key": "resp_missing_tracked"}


def test_listener_exception_is_isolated(chat):
    seen: list[str] = []

    def broken(_reason, _detail):
        raise RuntimeError("observer boom")

    chat.add_history_listener(broken)
    chat.add_history_listener(lambda reason, _detail: seen.append(reason))

    # Must not raise despite the broken listener.
    chat.rollback_provisional_generation("resp_1")

    assert seen == ["rollback_provisional_generation"]


def test_remove_history_listener_is_idempotent(chat):
    calls: list[str] = []
    fn = lambda reason, _detail: calls.append(reason)  # noqa: E731

    chat.add_history_listener(fn)
    chat.add_history_listener(fn)  # deduped
    chat.remove_history_listener(fn)
    chat.remove_history_listener(fn)  # unknown removal is a no-op

    chat.rollback_provisional_generation("resp_2")

    assert calls == []


def test_compact_audio_history_without_audio_does_not_notify(chat):
    calls: list[str] = []
    chat.add_history_listener(lambda reason, _detail: calls.append(reason))

    # Empty buffer: no audio part is replaced, so no history change event.
    chat.compact_audio_history(max_audio_turns=1)

    assert calls == []
