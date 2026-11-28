"""Node identity: node_id/unit_index on handlers, excluded from the wire protocol (M0)."""

from __future__ import annotations

from queue import Queue
from threading import Event
from types import SimpleNamespace

from speech_to_speech.baseHandler import BaseHandler
from speech_to_speech.pipeline.events import SpeechStartedEvent, TranscriptionCompletedEvent
from speech_to_speech.pipeline.messages import PIPELINE_END
from speech_to_speech.pipeline.observe.metrics import TimingRing


def test_event_node_id_excluded_from_serialization():
    bare = SpeechStartedEvent(turn_id="t1")
    stamped = SpeechStartedEvent(turn_id="t1")
    stamped.node_id = "vad"

    assert "node_id" not in stamped.model_dump()
    assert stamped.model_dump_json() == bare.model_dump_json()
    assert set(stamped.model_dump()) == set(bare.model_dump())


def test_completed_transcription_event_also_excludes_node_id():
    event = TranscriptionCompletedEvent(transcript="hi", node_id="transcription_notifier")

    assert "node_id" not in event.model_dump()
    assert event.node_id == "transcription_notifier"


def test_base_handler_defaults():
    handler = BaseHandler(Event(), Queue(), Queue())

    assert handler.node_id is None and handler.unit_index is None


class _EventEmitter(BaseHandler):
    def __init__(self, queue_out: Queue) -> None:
        super().__init__(Event(), Queue(), queue_out)

    def process(self, input):
        yield SpeechStartedEvent(turn_id="t1")


def _drive(handler: BaseHandler, *items: object) -> list:
    for item in items:
        handler.queue_in.put(item)
    handler.queue_in.put(PIPELINE_END)
    handler.run()
    drained = []
    while not handler.queue_out.empty():
        drained.append(handler.queue_out.get_nowait())
    return drained


def test_run_loop_stamps_emitted_event_with_node_id():
    handler = _EventEmitter(Queue())
    handler.node_id = "vad"

    drained = _drive(handler, object())

    event = next(item for item in drained if isinstance(item, SpeechStartedEvent))
    assert event.node_id == "vad"


def test_run_loop_stamps_forwarded_pipeline_event_with_node_id():
    # Events forwarded via process_pipeline_event take the second put site.
    forwarded = TranscriptionCompletedEvent(transcript="hi")
    handler = _EventEmitter(Queue())
    handler.node_id = "lm_processor"

    drained = _drive(handler, forwarded)

    assert drained[0] is forwarded and forwarded.node_id == "lm_processor"


def test_run_loop_keeps_existing_node_id():
    upstream = SpeechStartedEvent(turn_id="t1", node_id="stt")
    handler = _EventEmitter(Queue())
    handler.node_id = "transcription_notifier"

    drained = _drive(handler, upstream)

    assert drained[0] is upstream and upstream.node_id == "stt"


def test_run_loop_without_node_id_leaves_event_untouched():
    handler = _EventEmitter(Queue())

    drained = _drive(handler, object())

    event = next(item for item in drained if isinstance(item, SpeechStartedEvent))
    assert event.node_id is None


def _unit_with_roles(monkeypatch):
    from speech_to_speech import s2s_pipeline
    from speech_to_speech.arguments_classes.module_arguments import ModuleArguments
    from speech_to_speech.arguments_classes.vad_arguments import VADHandlerArguments
    from speech_to_speech.backend_registry import LLM_BACKENDS, STT_BACKENDS, TTS_BACKENDS, BackendSelection

    # bypass-notifier STT: the chain is VAD → STT → LM → processor → TTS.
    handlers = [SimpleNamespace(queue_out=Queue()) for _ in range(5)]
    roles = {
        "vad": handlers[0],
        "stt": handlers[1],
        "llm": handlers[2],
        "lm_processor": handlers[3],
        "tts": handlers[4],
    }
    monkeypatch.setattr(s2s_pipeline, "_build_handlers", lambda **_kwargs: (handlers, roles))
    unit = s2s_pipeline._build_pipeline_unit(
        index=7,
        stop_event=Event(),
        module_kwargs=ModuleArguments(),
        vad_handler_kwargs=VADHandlerArguments(),
        stt_backend=BackendSelection(STT_BACKENDS["openai"], {}),
        llm_backend=BackendSelection(LLM_BACKENDS["chat-completions"], {}),
        tts_backend=BackendSelection(TTS_BACKENDS["openai"], {}),
    )
    return unit, handlers


def test_assembly_stamps_role_name_and_unit_index(monkeypatch):
    unit, handlers = _unit_with_roles(monkeypatch)

    assert [handler.node_id for handler in handlers] == ["vad", "stt", "llm", "lm_processor", "tts"]
    assert {handler.unit_index for handler in handlers} == {7}
    assert unit.ports.handler("stt") is handlers[1]


def test_rebuilt_handler_inherits_node_identity(monkeypatch):
    from tests.test_stage_rebuild import _make_unit

    unit = _make_unit()
    old = unit.by_role("tts")
    old.node_id = "tts"
    old.unit_index = 3
    created = {}

    def fake_create(selection, context):
        created["ctx"] = context
        return SimpleNamespace(name="new-tts")

    monkeypatch.setattr("speech_to_speech.stage_rebuild.create_backend_handler", fake_create)

    from speech_to_speech.stage_rebuild import StageRebuilder

    StageRebuilder().rebuild(unit, "tts")

    new = unit.by_role("tts")
    assert new.node_id == "tts" and new.unit_index == 3


class _SkipAllHandler(BaseHandler):
    """Mimics handlers built with object.__new__: no __init__, so no node_id attribute."""

    def process(self, input):
        yield SpeechStartedEvent(turn_id="t1")

    def should_process_input(self, item) -> bool:
        return False


def test_uninitialized_handler_survives_run_loop():
    # Handlers created via object.__new__ lack node_id/counters; the run loop must
    # neither crash nor swallow output because of it.
    handler = object.__new__(_SkipAllHandler)
    handler.stop_event = Event()
    handler.queue_in = Queue()
    handler.queue_out = Queue()
    handler.pipeline_index = None
    handler.timings = TimingRing()

    drained = _drive(handler, object())

    assert [item for item in drained if item is not PIPELINE_END] == []


def test_uninitialized_handler_still_emits_output():
    handler = object.__new__(_EventEmitter)
    handler.stop_event = Event()
    handler.queue_in = Queue()
    handler.queue_out = Queue()
    handler.pipeline_index = None
    handler.timings = TimingRing()

    drained = _drive(handler, object())

    event = next(item for item in drained if isinstance(item, SpeechStartedEvent))
    assert event.node_id is None


def test_transcription_notifier_stamps_side_channel_events():
    from speech_to_speech.pipeline.messages import Transcription
    from speech_to_speech.STT.transcription_notifier import TranscriptionNotifier

    text_output = Queue()
    notifier = TranscriptionNotifier(
        Event(), Queue(), Queue(), setup_kwargs={"text_output_queue": text_output, "should_listen": Event()}
    )
    notifier.node_id = "transcription_notifier"
    list(notifier.process(Transcription(text="hello")))

    event = text_output.get_nowait()
    assert isinstance(event, TranscriptionCompletedEvent) and event.node_id == "transcription_notifier"
    assert "node_id" not in event.model_dump()


def test_stamp_node_helper_keeps_first_origin():
    from speech_to_speech.pipeline.events import stamp_node

    event = stamp_node(SpeechStartedEvent(turn_id="t1"), "stt")
    assert stamp_node(event, "transcription_notifier").node_id == "stt"
    assert stamp_node(SpeechStartedEvent(turn_id="t1"), None).node_id is None
