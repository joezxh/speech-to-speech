from __future__ import annotations

# ruff: noqa: I001

import logging
from queue import Empty, Queue
from threading import Event, Thread, current_thread
from time import perf_counter
from typing import Any, Generic, Iterator, TypeVar, cast

import numpy as np

from speech_to_speech.pipeline.control import PipelineControlMessage, is_control_message, SESSION_END
from speech_to_speech.pipeline.events import PipelineEvent, ResponseFailedEvent, TokenUsageEvent, stamp_node
from speech_to_speech.pipeline.log_context import pipeline_log_ctx
from speech_to_speech.pipeline.messages import (
    PIPELINE_END,
    AudioOutput,
    EndOfResponse,
    GenerateResponseRequest,
    TTSInput,
)
from speech_to_speech.pipeline.observe.metrics import TimingRing
from speech_to_speech.pipeline.transcript_logging import log_exception
from speech_to_speech.utils.model_monitor import get_model_monitor

logger = logging.getLogger(__name__)

InT = TypeVar("InT")
OutT = TypeVar("OutT")


class BaseHandler(Generic[InT, OutT]):
    """
    Base class for pipeline parts. Each part of the pipeline has an input and an output queue.
    The `setup` method along with `setup_args` and `setup_kwargs` can be used to address the specific requirements of the implemented pipeline part.
    To stop a handler properly, set the stop_event and, to avoid queue deadlocks, place PIPELINE_END in the input queue.
    Objects placed in the input queue will be processed by the `process` method, and the yielded results will be placed in the output queue.
    `SESSION_END` is a soft control message used to reset per-session state without stopping the handler thread.
    The cleanup method handles stopping the handler, and PIPELINE_END is placed in the output queue.

    Observation counters (design §6.1), written only by the handler thread and read by
    samplers: ``drop_stale_count`` counts inputs rejected by ``should_process_input``,
    ``node_error_count`` / ``last_error_summary`` count and describe swallowed
    ``process()`` failures. Class-level defaults keep them usable on handlers that
    were built without ``__init__``.
    """

    drop_stale_count: int = 0
    node_error_count: int = 0
    last_error_summary: str | None = None
    # R2 failure-policy enforcement (§4.4). Defaults preserve v1 behavior exactly:
    # enforce_failure_policy=False means the v2 path in the exception branch is skipped.
    enforce_failure_policy: bool = False
    failure_policy: str = "fail_turn"
    degraded: bool = False
    _consecutive_failures: int = 0

    def __init__(
        self,
        stop_event: Event,
        queue_in: Queue[InT | PipelineControlMessage | bytes],
        queue_out: Queue[OutT | PipelineControlMessage | bytes],
        setup_args: tuple[Any, ...] = (),
        setup_kwargs: dict[str, Any] = {},
        text_output_queue: Queue[Any] | None = None,
    ) -> None:
        self.stop_event = stop_event
        self.queue_in = queue_in
        self.queue_out = queue_out
        # R2 side-channel: fail_turn events are emitted here, never on queue_out, so
        # they cannot violate downstream type contracts (e.g. VAD expects VADAudio).
        # None until the assembler wires it from HandlerContext (M2); the contract is
        # landed in M1 so handlers/tests can set it directly.
        self.text_output_queue = text_output_queue
        self.retired = False
        self.pipeline_index: int | None = None
        # Node identity for observation (design §3.1); set by the assembler.
        self.node_id: str | None = None
        self.unit_index: int | None = None
        # The thread running run(), set there; None until the handler is started.
        self.thread: Thread | None = None
        # Shared monitor used by model handlers (TTS / STT / LLM) to record
        # per-call latency, resource usage and input/output payloads.
        self.monitor = get_model_monitor()
        try:
            self.setup(*setup_args, **setup_kwargs)
        except BaseException:
            try:
                self.cleanup()
            except BaseException:
                logger.warning("Handler cleanup failed after setup failure")
            raise
        self.timings = TimingRing()

    def setup(self, *arg: Any, **kwargs: Any) -> None:
        pass

    def process(self, input: InT) -> Iterator[OutT]:
        raise NotImplementedError

    def response_context_for(self, item: InT) -> dict[str, Any] | None:
        """R2: extract response identity for a fail_turn event (§4.4).

        Return ``{"response_key", "turn_id", "rev"}`` for the in-progress response
        that ``item`` belongs to, or ``None`` when no response can be closed (then the
        handler only counts the failure). Base returns None; handlers override per InT.
        """
        return None

    def should_process_input(self, item: InT) -> bool:
        if isinstance(item, TTSInput) and item.prefetch_transaction is not None:
            prefetch_transaction = item.prefetch_transaction
            # Hidden follow-up LM work may overlap the origin TTS, but synthesis
            # itself starts only after the standard response.create claims it.
            # Discard releases this serial worker without entering a TTS backend.
            while not self.stop_event.is_set() and not prefetch_transaction.wait_until_resolved(0.05):
                pass
            if not prefetch_transaction.claimed:
                logger.debug("%s: dropping unclaimed prefetch input", self.__class__.__name__)
                return False
        cancel_scope = getattr(self, "cancel_scope", None)
        cancel_generation = getattr(item, "cancel_generation", None)
        if (
            cancel_scope is not None
            and cancel_generation is not None
            and not isinstance(item, (EndOfResponse, TokenUsageEvent))
            and cancel_scope.is_stale(cancel_generation)
        ):
            logger.debug(
                "%s: dropping stale input for cancel generation %s",
                self.__class__.__name__,
                cancel_generation,
            )
            return False
        return True

    def should_emit_output(self, output: OutT) -> bool:
        return True

    def before_emit_output(self, output: OutT) -> None:
        pass

    def output_for_queue(self, output: OutT, source_input: InT) -> OutT | AudioOutput:
        cancel_generation = getattr(source_input, "cancel_generation", None)
        response_key = getattr(source_input, "response_key", None)
        cleanup_only = getattr(source_input, "cleanup_only", False)
        if (cancel_generation is not None or response_key is not None or cleanup_only) and (
            isinstance(output, bytes) or hasattr(output, "tobytes")
        ):
            audio = cast(bytes | np.ndarray, output)
            return AudioOutput(
                audio=audio,
                cancel_generation=cancel_generation,
                response_key=response_key,
                cleanup_only=cleanup_only,
            )
        return output

    def _stamp_node(self, output: OutT) -> OutT:
        # Keep the earliest origin: a forwarded event already carries its producer.
        # getattr: tests and backends build handlers via object.__new__ without __init__.
        if not isinstance(output, PipelineEvent):
            return output
        return cast(OutT, stamp_node(output, getattr(self, "node_id", None)))

    def process_pipeline_event(self, event: PipelineEvent) -> Iterator[Any]:
        """Forward ordered events, allowing downstream stages to flush audio first."""
        yield event

    def retire(self) -> None:
        """退役标记：线程退出但不向 queue_out 写 PIPELINE_END。

        模型重载时单个 handler 被替换；若写哨兵会级联停掉下游与发送循环。
        """
        self.retired = True
        # stop_event is shared by every handler of the unit. Swap in a private,
        # already-set one so only this thread exits; the old model is released by
        # cleanup() once the loop stops.
        self.stop_event = Event()
        self.stop_event.set()

    def run(self) -> None:
        # Recorded so a stage rebuild can wait for this thread before loading the
        # replacement model.
        self.thread = current_thread()
        try:
            self._run_loop()
        finally:
            try:
                self.cleanup()
            finally:
                if not getattr(self, "retired", False):
                    self.queue_out.put(PIPELINE_END)

    def _run_loop(self) -> None:
        if self.pipeline_index is not None:
            pipeline_log_ctx.set(self.pipeline_index)
        logger.debug(f"{self.__class__.__name__}: Handler thread started")
        pending_history: EndOfResponse | None = None
        while not self.stop_event.is_set():
            try:
                # Use timeout to check stop_event periodically
                item = self.queue_in.get(timeout=0.1)
            except Empty:
                continue

            if isinstance(item, PipelineControlMessage) and is_control_message(item, SESSION_END.kind):
                pending_history = None
                logger.debug(f"{self.__class__.__name__}: session end received")
                try:
                    self.on_session_end()
                except Exception as exc:
                    log_exception(logger, f"{self.__class__.__name__}: Error in on_session_end()", exc)
                self.queue_out.put(item)
                continue

            if isinstance(item, bytes) and item == PIPELINE_END:
                # sentinel signal to avoid queue deadlock
                logger.debug("Stopping thread")
                break

            if isinstance(item, PipelineControlMessage):
                logger.warning("%s: unexpected control message kind: %s", self.__class__.__name__, item.kind)
                continue

            typed_item = cast(InT, item)
            if isinstance(item, GenerateResponseRequest) and pending_history is not None:
                history = pending_history.history
                cancel_scope = getattr(self, "cancel_scope", None)
                tracker = getattr(self, "speculative_turns", None)
                # Read the next request only after the service decides the
                # previous history. Logical completion bypasses slow TTS.
                while history is not None and history.chat is item.runtime_config.chat:
                    if self.stop_event.is_set():
                        break
                    if (
                        cancel_scope is not None
                        and pending_history.cancel_generation is not None
                        and cancel_scope.is_stale(pending_history.cancel_generation)
                    ):
                        break
                    if tracker is not None and not tracker.is_latest(
                        pending_history.turn_id, pending_history.turn_revision
                    ):
                        break
                    if history.wait_until_resolved(0.05):
                        break
                pending_history = None
                if self.stop_event.is_set():
                    break
            if not self.should_process_input(typed_item):
                self.drop_stale_count += 1
                continue

            # Response events share the TTS queue with their audio. Forwarding
            # them here preserves the model's exact text/tool/audio order.
            if isinstance(item, PipelineEvent):
                for output in self.process_pipeline_event(item):
                    self.queue_out.put(self._stamp_node(output))
                continue

            start_time = perf_counter()
            try:
                for output in self.process(typed_item):
                    if not self.should_emit_output(output):
                        start_time = perf_counter()
                        continue
                    self.timings.record(perf_counter() - start_time, perf_counter())
                    if self.should_log_timing(output):
                        logger.log(self.timing_log_level, "%s: %.3f s", self.__class__.__name__, self.last_time)
                    self.before_emit_output(output)
                    queued_output = cast(
                        OutT | PipelineControlMessage | bytes,
                        self.output_for_queue(self._stamp_node(output), typed_item),
                    )
                    self.queue_out.put(queued_output)
                    if isinstance(typed_item, GenerateResponseRequest) and isinstance(queued_output, EndOfResponse):
                        pending_history = queued_output
                    start_time = perf_counter()
            except Exception as exc:
                log_exception(logger, f"{self.__class__.__name__}: Error in process()", exc)
                self.node_error_count += 1
                self.last_error_summary = f"{type(exc).__name__}: {exc}"[:200]
                # R2 (§4.4): v2 fail_turn enforcement. Skipped entirely for v1
                # (enforce_failure_policy defaults False), so existing behavior is
                # byte-for-byte unchanged when the flag is off.
                if self.enforce_failure_policy and self.failure_policy == "fail_turn":
                    self._consecutive_failures = getattr(self, "_consecutive_failures", 0) + 1
                    if self._consecutive_failures >= 3:
                        self.degraded = True
                    ctx = self.response_context_for(typed_item)
                    if ctx is not None:
                        side = getattr(self, "text_output_queue", None)
                        if side is not None:
                            side.put(
                                ResponseFailedEvent(
                                    message=(
                                        f"{self.__class__.__name__} failed: "
                                        f"{type(exc).__name__}: {exc}"
                                    ),
                                    turn_id=ctx.get("turn_id"),
                                    turn_revision=ctx.get("rev"),
                                    response_key=ctx.get("response_key"),
                                )
                            )
            else:
                # A clean process() resets the consecutive-failure streak.
                self._consecutive_failures = 0

    @property
    def last_time(self) -> float:
        return self.timings.last() or 0.0

    @property
    def min_time_to_debug(self) -> float:
        return 0.001

    @property
    def timing_log_level(self) -> int:
        return logging.DEBUG

    def should_log_timing(self, output: OutT) -> bool:
        return self.last_time > self.min_time_to_debug

    def cleanup(self) -> None:
        pass

    def on_session_end(self) -> None:
        pass
