"""M0.1: a model reload must leave the unit alive with the rebuilt handler running."""

from __future__ import annotations

import threading
import time
from queue import Empty, Queue
from threading import Event

import pytest

from speech_to_speech.api.openai_realtime.handler_lifecycle import ThreadManagerLifecycle
from speech_to_speech.api.openai_realtime.model_reload_executor import ReloadExecutor
from speech_to_speech.api.openai_realtime.pipeline_unit import PipelineUnit
from speech_to_speech.backend_registry import BackendSelection, BackendSpec
from speech_to_speech.baseHandler import BaseHandler
from speech_to_speech.configured_runtime import ConfiguredRuntime, ConfiguredRuntimeError
from speech_to_speech.pipeline.ports import PortRegistry
from speech_to_speech.stage_context import StageContextStore
from speech_to_speech.stage_rebuild import StageRebuilder
from speech_to_speech.utils.thread_manager import ThreadManager


class _Echo(BaseHandler):
    """tts(text) -> "tts:text"; optionally sleeps to mimic a slow model call."""

    def setup(self, gate: float = 0.0, started: Event | None = None) -> None:
        self.gate = gate
        self.started = started
        self.finished = False

    def process(self, input):
        if self.started is not None:
            self.started.set()
        if self.gate:
            time.sleep(self.gate)
        self.finished = True
        yield f"tts:{input}"


class _LM(BaseHandler):
    def process(self, input):
        yield f"lm:{input}"


def _spec(handler_cls: type[BaseHandler], kind: str = "tts") -> BackendSpec:
    def factory(context, config):
        return handler_cls(context.stop_event, context.queue_in, context.queue_out)

    return BackendSpec("fake", kind, dict, factory)


def _make_unit(*, stop_event: Event | None = None, gate: float = 0.0, with_lm: bool = False, started: Event | None = None):
    stop_event = stop_event or Event()
    lm_processed, lm_response, text_prompt, send_audio = Queue(), Queue(), Queue(), Queue()
    ports = PortRegistry()
    for name, queue in (
        ("lm_processed", lm_processed),
        ("lm_response", lm_response),
        ("text_prompt", text_prompt),
        ("tts_output", send_audio),
    ):
        ports.register_queue(name, queue)
    tts = _Echo(stop_event, lm_processed, send_audio, setup_kwargs={"gate": gate, "started": started})
    tts.node_id, tts.unit_index = "tts", 0
    ports.register_role("tts", tts)
    handlers = [tts]
    if with_lm:
        lm = _LM(stop_event, text_prompt, lm_response)
        lm.node_id = "llm"
        ports.register_role("llm", lm)
        handlers.insert(0, lm)
    unit = PipelineUnit.model_construct(
        index=0,
        stop_event=stop_event,
        should_listen=Event(),
        cancel_scope=None,
        speculative_turns=None,
        handlers=handlers,
        output_queue=send_audio,
        text_output_queue=Queue(),
        ports=ports,
        stage_context=StageContextStore(
            stt=BackendSelection(_spec(_Echo, "stt"), {}),
            llm=BackendSelection(_spec(_LM, "llm"), {}),
            tts=BackendSelection(_spec(_Echo), {}),
        ),
        maintenance=False,
        session=None,
    )
    return unit, lm_processed, send_audio


def _roundtrip(queue_in: Queue, queue_out: Queue, text: str, timeout: float = 3.0):
    queue_in.put(text)
    try:
        return queue_out.get(timeout=timeout)
    except Empty:
        return f"<no output within {timeout}s>"


def _reload(unit: PipelineUnit, lifecycle, module: str = "tts", **rebuilder_kwargs) -> dict:
    executor = ReloadExecutor([unit], rebuild=StageRebuilder(lifecycle=lifecycle, **rebuilder_kwargs).rebuild)
    return executor({"modules": [module], "scope": "all"}, lambda event: None)


def _flag_mode(**kwargs):
    unit, queue_in, queue_out = _make_unit(**kwargs)
    manager = ThreadManager([*unit.handlers])
    lifecycle = ThreadManagerLifecycle(manager)
    lifecycle.start_all()
    return unit, queue_in, queue_out, manager, lifecycle


# ---------------------------------------------------------------- retire


def test_retire_stops_only_the_owning_thread():
    shared = Event()
    first = _Echo(shared, Queue(), Queue())
    second = _Echo(shared, Queue(), Queue())

    first.retire()

    assert first.retired and first.stop_event.is_set()
    assert shared.is_set() is False
    assert second.stop_event is shared and second.stop_event.is_set() is False


# ---------------------------------------------------------------- flag mode (ThreadManager)


def test_reload_keeps_unit_alive_and_runs_rebuilt_handler():
    unit, queue_in, queue_out, manager, lifecycle = _flag_mode()
    old = unit.by_role("tts")
    try:
        assert _roundtrip(queue_in, queue_out, "hello") == "tts:hello"

        result = _reload(unit, lifecycle)

        new = unit.by_role("tts")
        assert result["status"] == "succeeded" and new is not old
        assert unit.stop_event.is_set() is False
        assert unit.maintenance is False
        assert new in manager.handlers and lifecycle.alive(new)
        assert old.thread.is_alive() is False
        # The rebuilt thread is part of the manager's bookkeeping so stop()/wait() cover it.
        assert len(manager.threads) == 2
        assert _roundtrip(queue_in, queue_out, "world") == "tts:world"
    finally:
        manager.stop()
    assert [thread.is_alive() for thread in manager.threads] == [False, False]


def test_rebuilt_handler_keeps_identity_and_wiring():
    unit, queue_in, queue_out, manager, lifecycle = _flag_mode()
    try:
        _reload(unit, lifecycle)
        new = unit.by_role("tts")
        assert new.node_id == "tts" and new.unit_index == 0
        assert new.stop_event is unit.stop_event
    finally:
        manager.stop()


def test_rebuild_waits_for_retired_thread_before_building_the_new_handler():
    started = Event()
    unit, queue_in, queue_out, manager, lifecycle = _flag_mode(gate=0.6, started=started)
    old = unit.by_role("tts")
    seen: dict[str, object] = {}
    original_factory = unit.stage_context.tts.spec.create_handler

    def spy_factory(context, config):
        seen["old_finished"] = old.finished
        seen["old_alive"] = old.thread.is_alive()
        return original_factory(context, config)

    unit.stage_context.tts = BackendSelection(BackendSpec("fake", "tts", dict, spy_factory), {})
    try:
        queue_in.put("slow")
        assert started.wait(2.0)

        _reload(unit, lifecycle)

        assert seen == {"old_finished": True, "old_alive": False}
        # The in-flight item is completed by the old handler before the new one starts.
        assert _roundtrip(queue_in, queue_out, "next") == "tts:slow"
        assert queue_out.get(timeout=3.0) == "tts:next"
    finally:
        manager.stop()


def test_llm_handler_rebuild_also_starts_the_rebuilt_thread():
    unit, queue_in, queue_out, manager, lifecycle = _flag_mode(with_lm=True)
    try:
        _reload(unit, lifecycle, module="llm")

        new = unit.by_role("llm")
        assert lifecycle.alive(new) and unit.stop_event.is_set() is False
    finally:
        manager.stop()


def test_rebuild_without_lifecycle_does_not_start_a_thread():
    unit, queue_in, queue_out, manager, lifecycle = _flag_mode()
    try:
        result = _reload(unit, lifecycle=None)

        assert result["status"] == "succeeded"
        assert getattr(unit.by_role("tts"), "thread", None) is None
    finally:
        manager.stop()


# ---------------------------------------------------------------- file mode (ConfiguredRuntime)


def _file_mode():
    runtime = ConfiguredRuntime(Event())
    unit, queue_in, queue_out = _make_unit(stop_event=Event())
    runtime._events.append(unit.stop_event)
    runtime._handlers.extend(unit.handlers)
    runtime.start()
    return runtime, unit, queue_in, queue_out


def test_configured_runtime_launches_rebuilt_handler_and_joins_it_on_stop():
    runtime, unit, queue_in, queue_out = _file_mode()
    try:
        assert _roundtrip(queue_in, queue_out, "hello") == "tts:hello"

        result = _reload(unit, lifecycle=runtime)

        assert result["status"] == "succeeded"
        assert _roundtrip(queue_in, queue_out, "world") == "tts:world"
        assert len(runtime._threads) == 2
    finally:
        # stop() raises when a thread survives the join, so reaching "stopped"
        # means the rebuilt handler's thread was joined like a startup thread.
        runtime.stop()
    assert runtime.state == "stopped"


def test_launch_requires_a_running_runtime():
    runtime = ConfiguredRuntime(Event())
    handler = _Echo(Event(), Queue(), Queue())

    with pytest.raises(ConfiguredRuntimeError, match="running"):
        runtime.launch(handler)

    assert getattr(handler, "thread", None) is None


# ---------------------------------------------------------------- provider wiring


def test_build_reload_provider_hands_the_lifecycle_to_the_rebuilder():
    from speech_to_speech.api.openai_realtime.reload_assembly import build_reload_provider

    lifecycle = object()
    _submit, coordinator = build_reload_provider([], lifecycle=lifecycle)

    assert coordinator.executor.rebuild.__self__.lifecycle is lifecycle


def test_thread_is_recorded_for_every_handler_runner():
    from speech_to_speech.pipeline.messages import PIPELINE_END

    handler = _Echo(Event(), Queue(), Queue())
    thread = threading.Thread(target=handler.run, daemon=True)
    thread.start()
    handler.queue_in.put(PIPELINE_END)
    thread.join(3.0)

    assert handler.thread is thread
