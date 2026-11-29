"""BaseHandler drop_stale / node_error counters without behavior change (M0)."""

from __future__ import annotations

from queue import Empty, Queue
from threading import Event

from speech_to_speech.baseHandler import BaseHandler
from speech_to_speech.pipeline.messages import PIPELINE_END
from speech_to_speech.pipeline.observe.metrics import TimingRing


def _drain(queue: Queue) -> list:
    items = []
    while True:
        try:
            items.append(queue.get_nowait())
        except Empty:
            return items


def _build(handler_cls: type[BaseHandler]) -> BaseHandler:
    return handler_cls(Event(), Queue(), Queue())


def _drive(handler: BaseHandler, *items: object) -> list:
    for item in items:
        handler.queue_in.put(item)
    handler.queue_in.put(PIPELINE_END)
    handler.run()
    return _drain(handler.queue_out)


class _PassThrough(BaseHandler):
    def process(self, input):
        yield input


class _RejectAll(BaseHandler):
    def should_process_input(self, item) -> bool:
        return False

    def process(self, input):
        yield input


class _Boom(BaseHandler):
    def process(self, input):
        raise RuntimeError("boom")
        yield  # pragma: no cover


def test_counters_start_zero():
    handler = _build(_PassThrough)

    assert handler.drop_stale_count == 0
    assert handler.node_error_count == 0
    assert handler.last_error_summary is None


def test_processed_input_does_not_touch_counters():
    handler = _build(_PassThrough)

    drained = _drive(handler, "a", "b")

    assert drained == ["a", "b", PIPELINE_END]
    assert handler.drop_stale_count == 0 and handler.node_error_count == 0


def test_drop_stale_counts_rejected_input():
    handler = _build(_RejectAll)

    drained = _drive(handler, "a", "b")

    assert handler.drop_stale_count == 2
    assert drained == [PIPELINE_END]


def test_node_error_counts_and_keeps_swallowing():
    handler = _build(_Boom)

    drained = _drive(handler, "a")

    assert handler.node_error_count == 1
    assert "RuntimeError" in handler.last_error_summary and "boom" in handler.last_error_summary
    # The exception is still swallowed: the thread finishes normally and the sentinel propagates.
    assert drained == [PIPELINE_END]


def test_node_error_counts_every_failure():
    handler = _build(_Boom)

    _drive(handler, "a", "b", "c")

    assert handler.node_error_count == 3 and handler.drop_stale_count == 0


class _Long(BaseHandler):
    def process(self, input):
        raise ValueError("x" * 5000)
        yield  # pragma: no cover


def test_last_error_summary_is_bounded():
    handler = _build(_Long)

    _drive(handler, "a")

    assert handler.node_error_count == 1
    assert len(handler.last_error_summary) == 200


def test_counters_are_per_instance():
    first = _build(_RejectAll)
    second = _build(_RejectAll)

    _drive(first, "a")

    assert first.drop_stale_count == 1 and second.drop_stale_count == 0


def test_uninitialized_handler_rejection_does_not_crash():
    # Handlers built with object.__new__ skip __init__; counting must still work.
    handler = object.__new__(_RejectAll)
    handler.stop_event = Event()
    handler.queue_in = Queue()
    handler.queue_out = Queue()
    handler.pipeline_index = None
    handler.timings = TimingRing()

    drained = _drive(handler, "a")

    assert drained == [PIPELINE_END] and handler.drop_stale_count == 1
