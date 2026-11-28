"""BaseHandler R2 fail_turn enforcement tests (M1 Task G, §4.4).

v1 behavior is preserved by the default ``enforce_failure_policy=False``; only when
both ``enforce_failure_policy`` and ``failure_policy == "fail_turn"`` does the v2
policy path run: count failures, emit ``ResponseFailedEvent`` on ``text_output_queue``
(never ``queue_out``) when ``response_context_for`` returns identity, and mark the
handler ``degraded`` after N consecutive failures.
"""

from __future__ import annotations

from queue import Empty, Queue
from threading import Event

from speech_to_speech.baseHandler import BaseHandler
from speech_to_speech.pipeline.events import ResponseFailedEvent
from speech_to_speech.pipeline.messages import PIPELINE_END


def _drain(queue: Queue) -> list:
    items = []
    while True:
        try:
            items.append(queue.get_nowait())
        except Empty:
            return items


class _Boom(BaseHandler):
    _ctx: dict | None = {"response_key": "rk", "turn_id": "t1", "rev": 2}

    def process(self, input):
        raise RuntimeError("boom")
        yield  # pragma: no cover

    def response_context_for(self, item):
        return self._ctx


def _build(enforce: bool = True, policy: str = "fail_turn", ctx: dict | None = _Boom._ctx) -> _Boom:
    handler = _Boom(Event(), Queue(), Queue(), text_output_queue=Queue())
    handler.enforce_failure_policy = enforce
    handler.failure_policy = policy
    handler._ctx = ctx
    return handler


def _drive(handler: BaseHandler, *items: object) -> list:
    for item in items:
        handler.queue_in.put(item)
    handler.queue_in.put(PIPELINE_END)
    handler.run()
    return _drain(handler.queue_out)


def test_fail_turn_emits_response_failed_on_text_output_queue():
    handler = _build()
    out = _drive(handler, "a")

    failures = _drain(handler.text_output_queue)
    assert len(failures) == 1
    assert isinstance(failures[0], ResponseFailedEvent)
    assert failures[0].turn_id == "t1"
    assert failures[0].turn_revision == 2
    assert failures[0].response_key == "rk"
    # Never leaks into queue_out: only the sentinel is propagated.
    assert out == [PIPELINE_END]
    assert not any(isinstance(x, ResponseFailedEvent) for x in out)
    assert handler.node_error_count == 1


def test_fail_turn_context_none_only_counts():
    handler = _build(ctx=None)
    _drive(handler, "a")

    assert _drain(handler.text_output_queue) == []
    assert handler.node_error_count == 1
    assert handler.degraded is False


def test_v1_default_does_not_enforce():
    handler = _build(enforce=False)
    out = _drive(handler, "a")

    # Default v1 behavior: exception swallowed, no side-channel event, degraded stays off.
    assert _drain(handler.text_output_queue) == []
    assert handler.node_error_count == 1
    assert handler.degraded is False
    assert out == [PIPELINE_END]


def test_other_policy_does_not_emit_failed_event():
    handler = _build(policy="skip")
    _drive(handler, "a")

    assert _drain(handler.text_output_queue) == []
    assert handler.degraded is False


def test_three_consecutive_failures_mark_degraded():
    handler = _build()
    _drive(handler, "a", "b", "c")

    assert handler.node_error_count == 3
    assert handler.degraded is True


def test_two_failures_do_not_mark_degraded():
    handler = _build()
    _drive(handler, "a", "b")

    assert handler.node_error_count == 2
    assert handler.degraded is False


def test_success_resets_failure_streak():
    # One success between failures must prevent the degraded latch.
    class _Flaky(BaseHandler):
        _calls = 0
        _ctx = {"response_key": "rk", "turn_id": "t1", "rev": 1}

        def process(self, input):
            _Flaky._calls += 1
            if _Flaky._calls in (1, 3):
                raise RuntimeError("boom")
            yield input

        def response_context_for(self, item):
            return self._ctx

    handler = _Flaky(Event(), Queue(), Queue(), text_output_queue=Queue())
    handler.enforce_failure_policy = True
    handler.failure_policy = "fail_turn"
    _drive(handler, "a", "b", "c", "d")  # fail, ok, fail, ok -> streak never reaches 3

    assert handler.degraded is False
    assert handler.node_error_count == 2
