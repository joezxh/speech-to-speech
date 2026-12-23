import asyncio
import hmac
import json
import logging
import os
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from queue import Empty, Queue
from threading import Event as ThreadingEvent
from typing import TYPE_CHECKING, Any, Callable, Literal, Optional, TypeVar

import numpy as np
from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, StreamingResponse
from openai.types.realtime import (
    ConversationItemCreateEvent,
    ConversationItemDeleteEvent,
    ConversationItemRetrieveEvent,
    ConversationItemTruncateEvent,
    InputAudioBufferAppendEvent,
    InputAudioBufferCommitEvent,
    OutputAudioBufferClearEvent,
    ResponseCancelEvent,
    ResponseCreateEvent,
    SessionUpdateEvent,
)
from pydantic import BaseModel, ValidationError
from starlette.websockets import WebSocketState

from speech_to_speech.api.openai_realtime.llm_proxy import LLMProxyConfig, mount_llm_proxy
from speech_to_speech.api.openai_realtime.openapi_meta import (
    API_DESCRIPTION,
    API_TITLE,
    API_VERSION,
    OPENAPI_TAGS,
    admin_error_response,
    install_websocket_docs,
)
from speech_to_speech.api.openai_realtime.pipeline_unit import PipelineUnit, SessionState
from speech_to_speech.api.openai_realtime.service import (
    PIPELINE_SAMPLE_RATE,
    build_error_event,
)
from speech_to_speech.api.openai_realtime.transports import (
    SessionTransport,
    WebSocketTransport,
    send_ws_event,
)
from speech_to_speech.api.openai_realtime.usage import aggregate_pool_usage
from speech_to_speech.agent.param_effects import (
    validate_backend_patch,
    validate_stage_patch,
)
from speech_to_speech.api.openai_realtime.visemes import SpeechToSpeechVisemesEvent
from speech_to_speech.pipeline.control import SESSION_END, PipelineControlMessage, is_control_message
from speech_to_speech.pipeline.events import (
    AssistantOutputEvent,
    AssistantResponseDoneEvent,
    AssistantToolCallReadyEvent,
    AudioInputCompletedEvent,
    PartialTranscriptionEvent,
    PipelineEvent,
    ResponseFailedEvent,
    ResponseGenerationDoneEvent,
    SpeechStartedEvent,
    SpeechStoppedEvent,
    TokenUsageEvent,
    TranscriptionCompletedEvent,
    TranscriptionFailedEvent,
)
from speech_to_speech.pipeline.log_context import pipeline_log_ctx
from speech_to_speech.pipeline.messages import AUDIO_RESPONSE_DONE, PIPELINE_END, AudioOutput
from speech_to_speech.pipeline.spec import introspection
from speech_to_speech.pipeline.speculative_turns import TurnOutputHeld
from speech_to_speech.pipeline.transcript_logging import log_exception
from speech_to_speech.unified_settings import get_settings

# aiortc (the 'webrtc' extra) is optional. Import it here, at module load,
# rather than lazily in the calls endpoint: the av/cryptography C extensions
# take up to a second to load cold, which would block the shared event loop —
# and every live conversation's audio — on the first WebRTC handshake.
try:
    from aiortc import RTCPeerConnection

    from speech_to_speech.api.openai_realtime.webrtc_session import (
        WebRTCSession,
        rtc_configuration_from_env,
    )

    WEBRTC_AVAILABLE = True
except ImportError:
    WEBRTC_AVAILABLE = False

logger = logging.getLogger(__name__)
MAX_AUDIO_BATCH_BYTES = 6400
# Upper bound on how long the event-driven send loop idles between output
# and shutdown. Queue puts wake it sooner; the timeout is only a lost-wakeup
# safety net (#692).
SEND_LOOP_WAIT_TIMEOUT_S = 1.0
# Held output and input terminals wait on state that changes without a queue
# write (response announcement, speculative reopen grace), so re-check them at
# the old poll cadence instead of the idle safety net (#692).
SEND_LOOP_HOLD_RETRY_S = 0.01
# How long the release path waits for SESSION_END to propagate through the
# handler chain back to output_queue before warning that the unit is stuck.
# Tests monkeypatch this to a small value since their fixtures usually skip
# the real handler chain.
SESSION_END_DRAIN_TIMEOUT_S = 10.0
# Past this, the unit is quarantined: its service session is unregistered
# (closing the chat so late handler output can't mutate or bill it), but the
# unit stays unclaimable. Releasing it instead would let a new client claim a
# unit whose handlers may still emit the previous session's output (e.g. a
# transcript, which carries no session identity and would be appended to the
# new session's conversation) — a cross-session leak. If SESSION_END does
# eventually drain, the chain has proven itself clean and the unit returns to
# the pool; a dead handler keeps it quarantined forever, visible in /v1/pool
# as "stuck".
SESSION_END_QUARANTINE_TIMEOUT_S = 180.0
QItem = TypeVar("QItem")


def _keep_cancel_bookkeeping(item: Any) -> bool:
    # Usage and lifecycle sentinels must survive cancellation queue flushes.
    # Dropping SESSION_END would leave the release path waiting forever.
    return isinstance(item, TokenUsageEvent) or _is_audio_done(item) or is_control_message(item, SESSION_END.kind)


def _keep_user_text_event(item: Any) -> bool:
    return isinstance(
        item,
        (
            SpeechStoppedEvent,
            PartialTranscriptionEvent,
            TranscriptionCompletedEvent,
            TranscriptionFailedEvent,
            AudioInputCompletedEvent,
        ),
    )


def _keep_pipeline_control(item: Any) -> bool:
    return isinstance(item, (PipelineControlMessage, bytes))


def _audio_payload(item: Any) -> Any:
    return item.audio if isinstance(item, AudioOutput) else item


def _audio_generation(item: Any) -> int | None:
    return item.cancel_generation if isinstance(item, AudioOutput) else None


def _audio_response_key(item: Any) -> str | None:
    return item.response_key if isinstance(item, AudioOutput) else None


def _audio_cleanup_only(item: Any) -> bool:
    return item.cleanup_only if isinstance(item, AudioOutput) else False


_RESPONSE_PIPELINE_EVENTS = (
    AssistantOutputEvent,
    AssistantResponseDoneEvent,
    ResponseFailedEvent,
)


def _keep_non_audio_output(item: Any) -> bool:
    """Preserve response bookkeeping when WebRTC clears buffered audio."""
    return _keep_cancel_bookkeeping(item) or isinstance(item, _RESPONSE_PIPELINE_EVENTS)


def _response_event_key(item: Any) -> str | None:
    if isinstance(item, _RESPONSE_PIPELINE_EVENTS):
        return item.response_key
    return None


def _response_key_is_obsolete(unit: PipelineUnit, session_id: str, response_key: str | None) -> bool:
    """Whether *response_key* belongs to a closed response rather than a queued one."""
    if response_key is None:
        return False
    st = unit.service._state(session_id)
    if response_key in st.closed_response_keys:
        return True
    return (
        st.in_response
        and st.current_response_key not in (None, response_key)
        and response_key not in st.pending_response_keys
    )


def _output_response_key(item: Any) -> str | None:
    if isinstance(item, AudioOutput):
        return item.response_key
    if isinstance(item, PipelineEvent):
        return getattr(item, "response_key", None)
    return None


def _output_is_held(unit: PipelineUnit, session_id: str, item: Any) -> bool:
    """Whether *item* must stay queued until its response or turn allows it.

    Holding never waits here, so speech and connection events keep flowing.
    Cancelled or obsolete response events are never held so they can be
    discarded immediately instead of head-of-line blocking later responses.
    """
    if isinstance(item, (*_RESPONSE_PIPELINE_EVENTS, AssistantToolCallReadyEvent, ResponseGenerationDoneEvent)):
        if _generation_is_discardable(unit, getattr(item, "cancel_generation", None)):
            return False
        if _response_key_is_obsolete(unit, session_id, getattr(item, "response_key", None)):
            return False
    response_key = _output_response_key(item)
    if response_key is not None and unit.service.response.is_response_output_blocked(session_id, response_key):
        return True
    return unit.service.is_turn_output_held(item)


def _discard_obsolete_response_key(unit: PipelineUnit, session_id: str, response_key: str | None) -> None:
    if response_key is None:
        return
    unit.service.close_response_key(session_id, response_key)
    logger.debug("Pipeline %d: discarded obsolete response %s output", unit.index, response_key)


def _flush_queue(
    q: Queue[QItem],
    *,
    preserve: Callable[[QItem], bool] | None = None,
    on_discard: Callable[[QItem], None] | None = None,
) -> None:
    """Drain a queue, optionally preserving items matching *preserve*.

    Preserved items are re-inserted at the **front** of the queue
    (atomically under the queue's mutex) so they are processed before
    anything a pipeline thread may have enqueued during the drain.
    """
    preserved: list[QItem] = []
    while True:
        try:
            item = q.get_nowait()
            if preserve and preserve(item):
                preserved.append(item)
            elif on_discard is not None:
                on_discard(item)
        except Empty:
            break
    if preserved:
        with q.mutex:
            for item in reversed(preserved):
                q.queue.appendleft(item)
            q.not_empty.notify(len(preserved))
        # Re-insert bypasses NotifyingQueue.put; wake the send loop explicitly.
        notify = getattr(getattr(q, "_signal", None), "notify_threadsafe", None)
        if notify is not None:
            notify()


def _clean_unit(
    unit: PipelineUnit,
    preserve: Callable[[Any], bool] | None = None,
    on_discard: Callable[[Any], None] | None = None,
) -> None:
    """Cancel in-flight work and flush queues for a single pipeline unit.

    All four pipeline queues are drained — input audio, transcript-to-LM,
    LM-to-TTS output, and the text-event side channel — so pending work from
    a released session cannot be picked up by handlers and leak into the next
    session that claims this unit. SESSION_END is enqueued by the route
    handler *after* this returns to serve as the soft reset signal for
    stateful handlers.
    """
    unit.cancel_scope.cancel()
    _flush_queue(unit.input_queue)
    _flush_queue(unit.text_prompt_queue)
    _flush_queue(unit.output_queue, preserve=preserve, on_discard=on_discard)
    _flush_queue(unit.text_output_queue, preserve=preserve, on_discard=on_discard)
    unit.response_playing.clear()
    unit.cancel_scope.reset()
    unit.should_listen.set()


def _to_audio_bytes(chunk: Any) -> bytes:
    chunk = _audio_payload(chunk)
    if isinstance(chunk, PipelineControlMessage):
        raise TypeError(f"unexpected control message on audio output queue: {chunk!r}")
    if isinstance(chunk, np.ndarray) or hasattr(chunk, "tobytes"):
        return chunk.tobytes()
    return chunk


def _is_audio_done(item: Any) -> bool:
    payload = _audio_payload(item)
    return isinstance(payload, bytes) and payload == AUDIO_RESPONSE_DONE


def _is_pipeline_end(item: Any) -> bool:
    payload = _audio_payload(item)
    return isinstance(payload, bytes) and payload == PIPELINE_END


def _generation_is_discardable(unit: PipelineUnit, generation: int | None) -> bool:
    """Whether output tagged with *generation* should be dropped.

    A generation is discardable if it has been superseded (``is_stale``) or if the
    cancel scope is in its post-cancel discard window and this is not the current
    live generation. Shared by audio and assistant-text so the two paths stay in
    lockstep: dropping text whenever ``discarding`` is set (without this generation
    check) silently swallows the transcript of a fresh response when ``discarding``
    lingers — e.g. a superseded speculative turn whose TTS never emitted an
    AUDIO_RESPONSE_DONE sentinel, so response_done() never cleared the flag.
    """
    if generation is not None and unit.cancel_scope.is_stale(generation):
        return True
    if unit.cancel_scope.discarding and generation != unit.cancel_scope.generation:
        return True
    return False


def _should_discard_audio(unit: PipelineUnit, item: Any) -> bool:
    return _generation_is_discardable(unit, _audio_generation(item))


def _safe_unregister(unit: PipelineUnit, session_id: str) -> None:
    try:
        unit.service.unregister(session_id)
    except Exception:
        logger.exception(f"Pipeline {unit.index}: unregister failed for session {session_id}")


async def _release_unit_after_drain(unit: PipelineUnit, session: Any, session_id: str) -> None:
    """Wait for SESSION_END to propagate, then release the unit.

    Runs in its own asyncio task so the route handler's finally block can return
    immediately. The unit stays unavailable for new claims (unit.session != None)
    until SESSION_END travels all the way through the handler chain back to
    output_queue — observed by the send loop, which sets session.drained.

    Past SESSION_END_QUARANTINE_TIMEOUT_S (a wedged or dead handler thread) the
    unit is quarantined, NOT released: still-running handlers could emit the old
    session's output (transcripts carry no session identity) into whichever
    session claimed the unit next, and a dead handler would make the unit accept
    clients it can never serve. The session is unregistered right away so late
    output can't mutate or bill the closed conversation; the unit itself only
    returns to the pool if SESSION_END eventually drains, proving the chain is
    clean. Operators can spot quarantined units in `/v1/pool` (state "stuck").
    """
    elapsed = 0.0
    warned = False
    try:
        while not session.drained.is_set():
            await asyncio.sleep(0.05)
            elapsed += 0.05
            if not warned and elapsed >= SESSION_END_DRAIN_TIMEOUT_S:
                logger.warning(
                    f"Pipeline {unit.index}: SESSION_END not drained after {elapsed:.1f}s — "
                    f"unit will remain unavailable until handlers finish (session {session_id})"
                )
                warned = True
            if session.quarantined_at is None and elapsed >= SESSION_END_QUARANTINE_TIMEOUT_S:
                session.quarantined_at = time.monotonic()
                _safe_unregister(unit, session_id)
                logger.error(
                    f"Pipeline {unit.index}: SESSION_END still not drained after {elapsed:.0f}s — "
                    f"quarantining unit until the handler chain drains (session {session_id})"
                )
    finally:
        # Runs when the drain completed (chain proven clean) or the task is
        # cancelled at shutdown. Release unconditionally: even if unregister
        # raises, the unit must not stay claimed forever.
        try:
            _safe_unregister(unit, session_id)
        finally:
            unit.session = None
        recovered = " after quarantine" if session.quarantined_at is not None else ""
        logger.info(f"Pipeline {unit.index} released{recovered} (session {session_id} ended)")


# Strong references to in-flight drain-and-release tasks (asyncio only
# holds tasks weakly); each task removes itself on completion.
_release_tasks: set[asyncio.Task[None]] = set()


def _release_session(unit: PipelineUnit, session_id: str) -> None:
    """Start the release of a unit after its client disconnected.

    Shared by the WebSocket route's finally block and the WebRTC session's
    close callback. Marks the session as released, resets the unit, enqueues
    SESSION_END, and spawns the drain-and-release task — the unit stays
    claimed until SESSION_END propagates back to output_queue.
    """
    old_session = unit.session
    if old_session is None:
        # Already released (e.g. duplicate close callbacks racing).
        return
    old_session.released_at = time.monotonic()
    # The send loop can be parked on output from an unclaimed internal
    # prefetch. Invalidate that response while its connection state is still
    # registered, and drop the per-session held item so SESSION_END can drain.
    try:
        unit.service.close_pending_responses(session_id)
    except KeyError:
        pass

    def account_usage(item: Any) -> None:
        if not isinstance(item, TokenUsageEvent):
            return
        try:
            unit.service.dispatch_pipeline_event(session_id, item)
        except KeyError:
            # A duplicate close callback may race the drain task's unregister.
            logger.debug("Skipped late usage for unregistered session %s", session_id)

    if old_session.pending_output_item is not None:
        account_usage(old_session.pending_output_item)
        old_session.pending_output_item = None
    for item in old_session.pending_text_output_items:
        account_usage(item)
    old_session.pending_text_output_items.clear()
    _clean_unit(unit, on_discard=account_usage)
    # Tag SESSION_END with this session's id so that, after a force
    # release, a late arrival can't satisfy the next session's drain.
    unit.input_queue.put(PipelineControlMessage(SESSION_END.kind, session_id=session_id))
    task = asyncio.create_task(_release_unit_after_drain(unit, old_session, session_id))
    _release_tasks.add(task)
    task.add_done_callback(_release_tasks.discard)


async def _dispatch_client_event(
    unit: PipelineUnit,
    session_id: str,
    raw: dict[str, Any],
    transport: SessionTransport,
    *,
    transport_kind: str = "websocket",
) -> None:
    """Parse and apply one client event, replying over *transport*.

    Shared by both transports; ``transport_kind`` gates the events whose
    validity depends on how audio travels: ``input_audio_buffer.append`` is
    WebSocket-only (WebRTC audio arrives on the media track), and
    ``output_audio_buffer.clear`` is WebRTC-only (over WebSocket the unplayed
    audio sits client-side).
    """
    service = unit.service
    client_event_id = raw.get("event_id")

    async def send_correlated(events: list[Any]) -> None:
        if isinstance(client_event_id, str):
            for outgoing in events:
                if getattr(outgoing, "type", None) == "error":
                    outgoing.error.event_id = client_event_id
        await transport.send_events(events)

    event = service.parse_client_event(raw)
    if event is None:
        await send_correlated(
            [service.make_error(f"Unknown or invalid event: {raw.get('type')}", "unknown_or_invalid_event")]
        )
        return

    if isinstance(event, InputAudioBufferAppendEvent):
        if transport_kind == "webrtc":
            await send_correlated(
                [
                    service.make_error(
                        "In WebRTC mode audio arrives via the media track; input_audio_buffer.append is not supported.",
                        "invalid_event_for_transport",
                    )
                ]
            )
            return
        chunks = service.handle_audio_append(session_id, event)
        rt_cfg = service._state(session_id).runtime_config
        for chunk in chunks:
            unit.input_queue.put((chunk, rt_cfg))

    elif isinstance(event, InputAudioBufferCommitEvent):
        chunks, err = service.handle_audio_commit(session_id)
        rt_cfg = service._state(session_id).runtime_config
        for chunk in chunks:
            unit.input_queue.put((chunk, rt_cfg))
        if err:
            await send_correlated([err])

    elif isinstance(event, OutputAudioBufferClearEvent):
        if transport_kind != "webrtc":
            await send_correlated(
                [
                    service.make_error(
                        "output_audio_buffer.clear is only supported on the WebRTC transport.",
                        "invalid_event_for_transport",
                    )
                ]
            )
            return
        _flush_queue(unit.output_queue, preserve=_keep_non_audio_output)
        # The send loop may have stashed an audio chunk it pulled while batching;
        # it is consumed before the queue, so drop it too. Only touch the session
        # that sent the clear so a delayed event can't hit a replacement session.
        session = unit.session
        if (
            session is not None
            and session.session_id == session_id
            and session.pending_output_item is not None
            and not _keep_non_audio_output(session.pending_output_item)
        ):
            session.pending_output_item = None
        service.truncate_unplayed_audio(session_id, transport.discard_pending_audio())

    elif isinstance(event, SessionUpdateEvent):
        err = service.handle_session_update(session_id, event)
        if err:
            await send_correlated([err])
        else:
            await send_correlated([service.build_session_updated(session_id)])

    elif isinstance(event, ConversationItemCreateEvent):
        events = service.handle_conversation_item_create(session_id, event)
        if events:
            await send_correlated(events)

    elif isinstance(event, ConversationItemDeleteEvent):
        events = service.handle_conversation_item_delete(session_id, event)
        if events:
            await send_correlated(events)

    elif isinstance(event, ConversationItemRetrieveEvent):
        # The stock Agents SDK (>= 0.20) sends this after every completed
        # input transcription to refresh its local copy of the user item.
        await send_correlated(service.handle_conversation_item_retrieve(session_id, event))

    elif isinstance(event, ConversationItemTruncateEvent):
        # The client's playback position replaces the server's estimate. No
        # conversation.item.truncated acknowledgement is sent.
        service.handle_conversation_item_truncate(session_id, event)

    elif isinstance(event, ResponseCreateEvent):
        result = service.handle_response_create(session_id, event)
        if result:
            response_key = None
            if result.type != "error":
                unit.cancel_scope.new_response()
                response_key = service._state(session_id).current_response_key
            await send_correlated([result])
            if result.type == "response.created":
                service.response.mark_response_created_sent(session_id, response_key)

    elif isinstance(event, ResponseCancelEvent):
        st = service._state(session_id)
        had_response = st.in_response or st.response_pending
        if had_response:
            unit.cancel_scope.cancel()
            _flush_queue(unit.text_prompt_queue, preserve=_keep_pipeline_control)
        _flush_queue(unit.output_queue, preserve=_keep_cancel_bookkeeping)
        _flush_queue(unit.text_output_queue, preserve=_keep_user_text_event)
        unplayed_ms = transport.discard_pending_audio()
        events = service.handle_response_cancel(session_id)
        service.truncate_unplayed_audio(session_id, unplayed_ms)
        if events:
            await send_correlated(events)
        unit.response_playing.clear()
        unit.output_signal.notify_threadsafe()


def _admin_error(status: int, code: str, message: str, details: Any = None) -> JSONResponse:
    """The console API's error body, so the platform can pass it through as is.

    `message` never echoes an input value: the payload this route carries can
    hold a prompt, and a prompt is not something to put in a log line.
    """
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message, "details": details or []}},
    )


def _admin_bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    return header[7:].strip() if header.lower().startswith("bearer ") else ""


def _send_loop_wait_timeout(unit: PipelineUnit) -> float:
    """Choose how long the send loop may idle before re-checking local state.

    Truly idle units (including unclaimed ones) use the long safety-net
    timeout. Held pending output and input terminals still depend on timed
    gates that do not write queues, so they keep the historical 10 ms retry.
    """
    session = unit.session
    if session is None:
        return SEND_LOOP_WAIT_TIMEOUT_S
    if session.pending_output_item is not None or session.pending_text_output_items:
        return SEND_LOOP_HOLD_RETRY_S
    session_id = session.session_id
    if not session_id:
        return SEND_LOOP_WAIT_TIMEOUT_S
    try:
        pending_terminals = unit.service._state(session_id).pending_input_terminals
    except KeyError:
        return SEND_LOOP_WAIT_TIMEOUT_S
    if pending_terminals:
        return SEND_LOOP_HOLD_RETRY_S
    return SEND_LOOP_WAIT_TIMEOUT_S


def _pipeline_output_ready(unit: PipelineUnit) -> bool:
    """Check for consumable work, respecting the serial output hold barrier."""
    if not unit.text_output_queue.empty():
        return True
    session = unit.session
    if session is not None:
        session_id = session.session_id
        if any(not _output_is_held(unit, session_id, item) for item in session.pending_text_output_items):
            return True
        if session.pending_output_item is not None:
            # Later output must not overtake a held item. Text events can still
            # run above, including speech that cancels this response.
            return not _output_is_held(unit, session_id, session.pending_output_item)
    return not unit.output_queue.empty()


async def _wait_for_pipeline_output(unit: PipelineUnit) -> None:
    """Idle the send loop until a producer signals work or the timeout expires.

    Replaces fixed 10 ms polling (#692): puts on either output queue fire the
    unit's signal, held output re-checks after the hold retry, and the idle
    timeout bounds the delay of any missed signal. Shutdown cancels this wait
    via the send task.
    """
    if _pipeline_output_ready(unit):
        # Notifications coalesce; drain existing work before waiting for a new
        # one. Yield so a backlog cannot starve client cancellation or shutdown.
        await asyncio.sleep(0)
        return
    try:
        async with asyncio.timeout(_send_loop_wait_timeout(unit)):
            await unit.output_signal.wait()
    except TimeoutError:
        pass


def create_app(
    pool: list[PipelineUnit],
    stop_event: ThreadingEvent,
    llm_proxy_config: LLMProxyConfig | None = None,
    *,
    agent: Any | None = None,
    runtime_graph_provider: Callable[[], dict[str, Any] | None] | None = None,
) -> FastAPI:
    # M5: process-wide metric bus + 1 Hz sampler (spec §6.1 / §6.2). The bus is
    # fed by the sampler and by the data-path turn hooks (Task C);
    # GET /internal/metrics/stream drains it. boot_id reuses
    # introspection.BOOT_ID so /graph and the stream agree on process identity.
    # Created per create_app call (not module-level) so tests that build apps
    # get an independent bus.
    from speech_to_speech import __version__ as _engine_version
    from speech_to_speech.pipeline.observe import (
        MetricBus,
        Sampler,
        collect_pool_stats,
    )
    from speech_to_speech.pipeline.observe.sse import metrics_event_stream

    _metric_bus = MetricBus(boot_id=introspection.BOOT_ID)
    _metric_sampler = Sampler(_metric_bus, lambda: collect_pool_stats(pool))
    # Expose the bus to the data path: additive §6.3 turn-frame hooks emit here
    # when a bus is registered and are no-ops everywhere else (flag mode/tests).
    from speech_to_speech.pipeline.observe.hooks import register_metric_bus

    register_metric_bus(_metric_bus, _metric_sampler.clock)

    @asynccontextmanager
    async def pipeline_lifespan(app: FastAPI) -> AsyncIterator[None]:
        # One send loop per pipeline unit; notifications wake it to forward
        # queued output to the transport currently attached via unit.session.
        _metric_sampler.start()
        send_tasks = [asyncio.create_task(_send_loop_for(unit)) for unit in pool]
        yield
        _metric_sampler.stop()
        for task in send_tasks:
            task.cancel()
        for task in send_tasks:
            try:
                await task
            except asyncio.CancelledError:
                pass
        for unit in pool:
            sess = unit.session
            if sess is not None and sess.transport is not None:
                try:
                    await sess.transport.close()
                except Exception:
                    pass

    lifespan = pipeline_lifespan

    app = FastAPI(
        lifespan=lifespan,
        title=API_TITLE,
        version=API_VERSION,
        description=API_DESCRIPTION,
        openapi_tags=OPENAPI_TAGS,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    # FastAPI cannot express WebSocket routes in OpenAPI; inject the /v1/realtime
    # entry so the realtime entry point is documented in Swagger UI too.
    install_websocket_docs(app)

    llm_proxy_usage = mount_llm_proxy(app, llm_proxy_config)

    # Standalone services used to be injected only by build-time patches into
    # the container image. Mount them here so a source-tree start exposes the
    # same endpoint set. All three read their switches from the process env.
    from speech_to_speech.api.openai_realtime.agent_routes import mount_agent
    from speech_to_speech.api.openai_realtime.audio_services import mount_audio_services
    from speech_to_speech.api.openai_realtime.emotion_local_service import mount_emotion_local
    from speech_to_speech.api.openai_realtime.emotion_routes import mount_emotion
    from speech_to_speech.api.openai_realtime.visemes_routes import mount_visemes
    from speech_to_speech.api.openai_realtime.voiceprint_routes import mount_voiceprint

    mount_audio_services(app, pool)
    mount_voiceprint(app, pool)
    # SER_PROVIDER=local registers the in-process SenseVoice SER endpoints
    # first; mount_emotion() then sees the path exists and skips the proxy.
    mount_emotion_local(app, pool)
    mount_emotion(app)
    mount_visemes(app, pool)
    # The agent endpoints are always registered: without --with-agent they
    # answer 503 agent_disabled, so the contract never depends on a switch.
    mount_agent(app, agent, pool)

    def _claim_unit(transport: SessionTransport | None) -> PipelineUnit | None:
        """Atomically (between asyncio yield points) reserve the first idle unit.

        Creates a placeholder SessionState that the caller fills in with the
        session_id after RealtimeService.register(). The WebRTC route claims
        with transport=None and attaches the session object once constructed.
        """
        for unit in pool:
            if unit.session is None and not getattr(unit, "maintenance", False):
                unit.session = SessionState(transport=transport)
                return unit
        return None

    @app.websocket("/v1/realtime")
    async def realtime_endpoint(ws: WebSocket) -> None:
        offered_subprotocols = {
            protocol.strip() for protocol in ws.headers.get("sec-websocket-protocol", "").split(",")
        }
        await ws.accept(subprotocol="realtime" if "realtime" in offered_subprotocols else None)

        transport = WebSocketTransport(ws)
        unit = _claim_unit(transport)
        if unit is None:
            logger.warning(f"Rejected connection: all {len(pool)} pipeline slots in use")
            # Stateless error event — rejection is not chargeable to any unit's usage metrics.
            await send_ws_event(
                ws,
                build_error_event(
                    f"All {len(pool)} session slots are in use. Disconnect an existing client first.",
                    error_type="session_limit_reached",
                ),
            )
            await ws.close(code=1008, reason="All session slots are in use")
            return

        pipeline_log_ctx.set(unit.index)
        # _claim_unit guarantees unit.session is not None for the returned unit.
        assert unit.session is not None
        # Everything after the claim runs inside try so the finally below always
        # releases the unit, even if session setup fails.
        session_id = ""
        kv_queue: Queue | None = None
        try:
            session_id = unit.service.register()
            unit.session.session_id = session_id
            logger.info(f"Client connected to pipeline {unit.index} (session {session_id})")

            # Per-connection KV probe fanout (W3/W5): subscribe to the process
            # broker and forward only this connection's events as
            # {"type":"kv_probe","event":{...}} frames. Subscription is cheap
            # and empty when the probe manager is disabled.
            try:
                from speech_to_speech.pipeline.kv_probe_observability import get_probe_broker

                kv_queue = get_probe_broker().subscribe()
            except Exception:  # noqa: BLE001 - observability must not break the WS session
                logger.debug("KV probe broker subscribe failed", exc_info=True)
                kv_queue = None

            async def _drain_kv_probe() -> None:
                """Non-blocking broker -> WS pump, serialized with transport sends."""
                if kv_queue is None:
                    return
                forwarded = 0
                while forwarded < 32:
                    try:
                        probe_event = kv_queue.get_nowait()
                    except Empty:
                        break
                    forwarded += 1
                    if not isinstance(probe_event, dict):
                        continue
                    if probe_event.get("session_id") != session_id:
                        continue
                    if ws.application_state != WebSocketState.CONNECTED:
                        return
                    try:
                        # Same lock the transport uses for its outbound events so
                        # a kv_probe frame can never interleave a partial JSON frame.
                        async with transport._send_lock:
                            if ws.application_state == WebSocketState.CONNECTED:
                                await ws.send_json({"type": "kv_probe", "event": probe_event})
                    except Exception:  # noqa: BLE001 - dead socket/closed state: stop pumping
                        logger.debug("KV probe WS forward failed", exc_info=True)
                        return

            # Defensive: drain edge queues and reset events so stale data from a
            # previous session that survived SESSION_END propagation doesn't leak.
            _clean_unit(unit)

            await send_ws_event(ws, unit.service.build_session_created(session_id))

            while not stop_event.is_set():
                try:
                    raw = await asyncio.wait_for(ws.receive_json(), timeout=0.1)
                except asyncio.TimeoutError:
                    await _drain_kv_probe()
                    continue

                await _dispatch_client_event(unit, session_id, raw, transport)
                await _drain_kv_probe()

        except WebSocketDisconnect:
            logger.info(f"Client {session_id} disconnected from pipeline {unit.index}")
        except Exception as exc:
            log_exception(logger, f"Client {session_id} on pipeline {unit.index} error", exc)
        finally:
            if kv_queue is not None:
                try:
                    from speech_to_speech.pipeline.kv_probe_observability import get_probe_broker

                    get_probe_broker().unsubscribe(kv_queue)
                except Exception:  # noqa: BLE001
                    logger.debug("KV probe broker unsubscribe failed", exc_info=True)
            # Hold the session reference: the send loop's snapshot will still resolve
            # to this object until we clear unit.session, so any handler output that
            # arrives during the drain window is sent to the now-closed ws (silently
            # dropped) instead of leaking to whichever client claims this unit next.
            # _release_session spawns the drain-and-release as a separate task so
            # this finally returns immediately. Awaiting here is unreliable: after
            # WebSocketDisconnect propagates, subsequent awaits in the same task
            # can be skipped/cancelled by Starlette's runner and never resume.
            _release_session(unit, session_id)

    @app.get(
        "/v1/realtime/capabilities",
        summary="实时能力探测",
        description=(
            "返回每个 pipeline 实例支持的语种与能力矩阵（STT/TTS 自动语言检测、会话语种等）。\n\n"
            "调用方可据此决定会话该用哪种语言，或在前端做能力驱动的降级提示。\n\n"
            "```bash\ncurl http://localhost:8765/v1/realtime/capabilities\n```"
        ),
        tags=["观测与运维"],
        response_description="能力矩阵",
        responses={
            200: {
                "description": "每个实例的能力矩阵。",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "pipelines": {
                                    "type": "array",
                                    "description": "各 pipeline 实例的能力。",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "index": {"type": "integer", "example": 0},
                                            "stt": {"type": "object", "description": "STT 支持的语言与自动检测能力。"},
                                            "tts": {"type": "object", "description": "TTS 支持的语言与自动检测能力。"},
                                            "conversation": {"type": "object", "description": "会话可选语言。"},
                                        },
                                    },
                                }
                            },
                        },
                        "example": {"pipelines": [{"index": 0, "stt": {"supports_auto": False}}]},
                    }
                },
            }
        },
    )
    async def capabilities_endpoint() -> dict[str, Any]:
        return {
            "pipelines": [{"index": unit.index, **unit.service.get_language_capabilities()} for unit in pool],
        }

    @app.get(
        "/v1/usage",
        summary="累计用量统计",
        description=(
            "返回自进程启动以来的累计用量：会话数、轮次、输入/输出 token、"
            "错误计数（按类型聚合）以及 LLM 代理流量。\n\n"
            "数值字段跨实例求和，字典字段逐叶子合并。\n\n"
            "```bash\ncurl http://localhost:8765/v1/usage\n```"
        ),
        tags=["观测与运维"],
        response_description="累计用量",
        responses={
            200: {
                "description": "累计用量统计。",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "connections": {"type": "integer", "description": "累计会话连接数。", "example": 3},
                                "turns": {"type": "integer", "description": "累计对话轮次。", "example": 20},
                                "input_tokens": {"type": "integer", "description": "累计输入 token。", "example": 1109},
                                "output_tokens": {"type": "integer", "description": "累计输出 token。", "example": 41416},
                                "responses_completed": {"type": "integer", "description": "正常完成的响应数。", "example": 11},
                                "responses_cancelled": {"type": "integer", "description": "被取消/打断的响应数。", "example": 2},
                                "errors_by_type": {
                                    "type": "object",
                                    "description": "按错误类型聚合的计数。",
                                    "additionalProperties": {"type": "integer"},
                                    "example": {"response_failed": 0},
                                },
                                "llm_proxy": {
                                    "type": "object",
                                    "description": "LLM 代理流量统计。",
                                    "additionalProperties": True,
                                },
                            },
                        },
                        "example": {
                            "connections": 3,
                            "turns": 20,
                            "input_tokens": 1109,
                            "output_tokens": 41416,
                            "responses_completed": 11,
                            "responses_cancelled": 2,
                            "errors_by_type": {},
                            "llm_proxy": {"requests": 0},
                        },
                    }
                },
            }
        },
    )
    async def usage_endpoint() -> dict[str, Any]:
        # Aggregate usage across the pool (shared with /v1/agent/usage, so the
        # observability endpoint and the agent's own counters cannot drift).
        total = aggregate_pool_usage(pool)
        # Additive section: proxy traffic is app-level, not per-unit, so it
        # lands after the per-unit merge and never collides with unit keys.
        total["llm_proxy"] = llm_proxy_usage.model_dump()
        return total

    @app.get(
        "/v1/pool",
        summary="实例池状态",
        description=(
            "返回 pipeline 实例池的容量与占用情况。\n\n"
            "* `size`：实例总数；`in_use`：当前被会话占用的实例数。\n"
            "* `units[].state` 取值：`idle`（空闲）、`active`（会话进行中）、"
            "`draining`（客户端已断开，等待 SESSION_END 排空）、`stuck`（排空超时，需人工介入）、"
            "`maintenance`（模型重载中，不接新会话）。\n\n"
            "```bash\ncurl http://localhost:8765/v1/pool\n```"
        ),
        tags=["观测与运维"],
        response_description="实例池状态",
        responses={
            200: {
                "description": "实例池容量与占用。",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "size": {"type": "integer", "description": "实例总数。", "example": 1},
                                "in_use": {"type": "integer", "description": "被占用的实例数。", "example": 1},
                                "units": {
                                    "type": "array",
                                    "description": "各实例状态。",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "index": {"type": "integer", "example": 0},
                                            "state": {
                                                "type": "string",
                                                "enum": ["idle", "active", "draining", "stuck", "maintenance"],
                                                "description": "实例状态。",
                                                "example": "active",
                                            },
                                            "session_id": {"type": "string", "nullable": True, "example": "session_abc123"},
                                            "draining_for_s": {"type": "number", "description": "已排空的秒数（仅 draining/stuck）。"},
                                            "stuck_for_s": {"type": "number", "description": "卡住的秒数（仅 stuck）。"},
                                        },
                                    },
                                },
                            },
                        },
                        "example": {
                            "size": 1,
                            "in_use": 1,
                            "units": [{"index": 0, "state": "active", "session_id": "session_abc123"}],
                        },
                    }
                },
            }
        },
    )
    async def pool_endpoint() -> dict[str, Any]:
        now = time.monotonic()

        def _state(u: PipelineUnit) -> dict[str, Any]:
            if getattr(u, "maintenance", False):
                return {"index": u.index, "state": "maintenance", "session_id": None}
            s = u.session
            if s is None:
                return {"index": u.index, "state": "idle", "session_id": None}
            if s.released_at is None:
                return {"index": u.index, "state": "active", "session_id": s.session_id}
            # Drain wait gave up (quarantine timeout): the unit stays occupied
            # until SESSION_END actually drains — possibly forever if a handler
            # thread died. Surfaced distinctly so operators can act on it.
            if s.quarantined_at is not None:
                return {
                    "index": u.index,
                    "state": "stuck",
                    "session_id": s.session_id,
                    "draining_for_s": round(now - s.released_at, 2),
                    "stuck_for_s": round(now - s.quarantined_at, 2),
                }
            # released by client but SESSION_END hasn't drained yet → unit
            # is still occupied; surface elapsed time so operators can spot
            # stuck handlers.
            return {
                "index": u.index,
                "state": "draining",
                "session_id": s.session_id,
                "draining_for_s": round(now - s.released_at, 2),
            }

        return {
            "size": len(pool),
            # 维护中的实例计入占用，避免 console 分配器把会话派到即将重载的 unit。
            "in_use": sum(
                1 for u in pool if u.session is not None or getattr(u, "maintenance", False)
            ),
            "units": [_state(u) for u in pool],
        }

    class _InternalPayload(BaseModel):
        scope: Literal["all", "pipeline", "session"] = "all"
        target: int | str | None = None
        session: dict[str, Any]

    def _internal_error(status: int, code: str, message: str) -> JSONResponse:
        return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)

    def _bearer(request: Request) -> str:
        header = request.headers.get("authorization", "")
        return header[7:].strip() if header.lower().startswith("bearer ") else ""

    def _require_internal_token(request: Request) -> JSONResponse | None:
        """Fail-closed S2S_INTERNAL_TOKEN check shared by all /internal/* routes.

        Returns None when the caller is authorized; otherwise the 503/401 error
        response to return. With no token configured every internal route refuses
        all traffic, so a stripped-down deploy cannot expose unauthenticated
        introspection on loopback (same policy as /internal/sessions/update).
        """
        expected = get_settings().get_str("integrations.internal.token", "").strip()
        if not expected:
            return _internal_error(503, "internal_token_missing", "S2S_INTERNAL_TOKEN is not configured")
        if not hmac.compare_digest(_bearer(request).encode(), expected.encode()):
            return _internal_error(401, "unauthorized", "invalid internal token")
        return None

    @app.post("/internal/sessions/update", include_in_schema=False)
    async def internal_sessions_update(request: Request) -> JSONResponse:
        """Fan a ``session.update`` out to live connections (console-only).

        Fail closed: with no token configured the route refuses everything, so a
        stripped-down deploy cannot accidentally expose an unauthenticated
        config push on loopback.
        """
        auth_error = _require_internal_token(request)
        if auth_error is not None:
            return auth_error

        try:
            payload = _InternalPayload.model_validate(await request.json())
            # `type` is the union's only discriminator, so a partial session has
            # to be labelled before it can be parsed (same shape the console
            # sends through `/admin/sessions/update`).
            event = SessionUpdateEvent(type="session.update", session={"type": "realtime", **payload.session})
        except ValidationError as exc:
            detail = exc.errors()[0] if exc.errors() else {}
            return _internal_error(400, "invalid_request_error", str(detail.get("msg", "invalid payload")))

        if payload.scope == "pipeline" and payload.target is None:
            return _internal_error(400, "invalid_request_error", "scope=pipeline requires target")

        only = str(payload.target) if payload.scope == "session" and payload.target is not None else None
        if payload.scope == "session" and only is None:
            return _internal_error(400, "invalid_request_error", "scope=session requires target")

        updated: list[str] = []
        failed: list[dict[str, str]] = []
        for unit in pool:
            if payload.scope == "pipeline" and unit.index != int(payload.target):
                continue
            for session_id in unit.service.active_connection_ids():
                if only is not None and session_id != only:
                    continue
                error = unit.service.session.handle_session_update(session_id, event)
                if error is None:
                    updated.append(session_id)
                else:
                    code = getattr(getattr(error, "error", None), "code", None) or "invalid_request_error"
                    failed.append({"session_id": session_id, "error": str(code)})
        return JSONResponse({"updated": updated, "failed": failed})

    # ── P0 热更新路由 ─────────────────────────────────────────────────────────

    class _ConfigPatchPayload(BaseModel):
        stage: Literal["stt", "vad", "llm", "tts", "*"] | list[Literal["stt", "vad", "llm", "tts"]] = "*"
        unit_index: Optional[int] = None
        patch: dict[str, Any]

    @app.post("/internal/config/patch", include_in_schema=False)
    async def internal_config_patch(request: Request) -> JSONResponse:
        """P0 热更新入口 — 把 patch 下发到指定 stage 的 handler.apply_config_update。

        Payload::

            {"stage": "stt",              // or "vad"/"llm"/"tts"/"*" or ["stt","tts"]
             "unit_index": 0,             // null = 所有 pipeline unit
             "patch": {"hotwords": [...]}}

        Response::

            {"results": [{"unit_index": 0, "stage": "stt",
                          "applied": ["hotwords"], "failed": []}]}

        Fail-closed: 复用 S2S_INTERNAL_TOKEN 鉴权（同 /internal/sessions/update）。
        patch 里每个字段会被 `Base*Handler._hot_reloadable_fields()` 白名单过滤，
        所以 YAML 里没有标 hot_reloadable=True 的字段会自动落到 failed 列表。
        """
        auth_error = _require_internal_token(request)
        if auth_error is not None:
            return auth_error

        try:
            payload = _ConfigPatchPayload.model_validate(await request.json())
        except ValidationError as exc:
            detail = exc.errors()[0] if exc.errors() else {}
            return _internal_error(400, "invalid_request_error", str(detail.get("msg", "invalid payload")))

        patch = payload.patch
        if not patch:
            return _internal_error(400, "invalid_request_error", "patch must be non-empty")

        # 展开 stage 列表
        if isinstance(payload.stage, str):
            stages = ["stt", "vad", "llm", "tts"] if payload.stage == "*" else [payload.stage]
        else:
            stages = list(payload.stage)

        results: list[dict[str, Any]] = []
        target_units = (
            [u for u in pool if u.index == payload.unit_index]
            if payload.unit_index is not None
            else list(pool)
        )

        for unit in target_units:
            for stage in stages:
                try:
                    handler = unit.by_role(stage)
                except KeyError:
                    results.append({
                        "unit_index": unit.index,
                        "stage": stage,
                        "applied": [],
                        "failed": [f"stage_not_registered:{stage}"],
                    })
                    continue

                apply_fn = getattr(handler, "apply_config_update", None)
                if not callable(apply_fn):
                    results.append({
                        "unit_index": unit.index,
                        "stage": stage,
                        "applied": [],
                        "failed": ["handler_missing_apply_config_update"],
                    })
                    continue

                # 防御性值域校验（param_effects 真源）：stage 级类型校验 +
                # 已知后端时 choices/min/max 精确校验；非法值进 failed 回报。
                store = getattr(unit, "stage_context", None)
                backend = None
                if store is not None and stage in ("stt", "llm", "tts"):
                    try:
                        backend = store.selections({"stt": "asr", "llm": "llm", "tts": "tts"}[stage]).name
                    except Exception:  # noqa: BLE001 - 上下文缺失时退化为 stage 级校验
                        backend = None
                if backend:
                    patch, rejected_pairs = validate_backend_patch(stage, backend, patch)
                else:
                    patch, rejected_pairs = validate_stage_patch(stage, patch)
                if not patch:
                    results.append({
                        "unit_index": unit.index,
                        "stage": stage,
                        "applied": [],
                        "failed": [f"{key}:{reason}" for key, reason in rejected_pairs],
                    })
                    continue

                applied, failed = apply_fn(patch)
                failed = failed + [f"{key}:{reason}" for key, reason in rejected_pairs]
                results.append({
                    "unit_index": unit.index,
                    "stage": stage,
                    "applied": applied,
                    "failed": failed,
                })

        return JSONResponse({"results": results})

    @app.get("/internal/model-cards", include_in_schema=False)
    async def internal_model_cards(request: Request) -> JSONResponse:
        """Registry snapshot for the local agent; console never calls this directly."""
        auth_error = _require_internal_token(request)
        if auth_error is not None:
            return auth_error
        from speech_to_speech.pipeline.spec.model_cards import build_model_cards

        return JSONResponse(build_model_cards())

    @app.post("/internal/validate", include_in_schema=False)
    async def internal_validate(request: Request) -> JSONResponse:
        """Offline config validation returning the full diagnostic list (spec §8.2)."""
        auth_error = _require_internal_token(request)
        if auth_error is not None:
            return auth_error
        try:
            payload = await request.json()
        except Exception:
            return _internal_error(400, "invalid_request_error", "request body must be valid JSON")
        if not isinstance(payload, dict) or "yaml_text" not in payload:
            return _internal_error(400, "invalid_request_error", "yaml_text is required")
        yaml_text = payload["yaml_text"]
        if not isinstance(yaml_text, str):
            return _internal_error(400, "invalid_request_error", "yaml_text must be a string")
        return JSONResponse(introspection.validate_yaml(yaml_text, payload.get("environ")))

    @app.get("/internal/catalog", include_in_schema=False)
    async def internal_catalog(request: Request) -> JSONResponse:
        """Engine-declared node catalog, backends, and constraints (spec §8.2)."""
        auth_error = _require_internal_token(request)
        if auth_error is not None:
            return auth_error
        return JSONResponse(introspection.build_catalog())

    @app.get("/internal/graph", include_in_schema=False)
    async def internal_graph(request: Request) -> JSONResponse:
        """Running pipeline graph: declared topology merged with runtime state (spec §8.2)."""
        auth_error = _require_internal_token(request)
        if auth_error is not None:
            return auth_error
        if runtime_graph_provider is None:
            return _internal_error(503, "graph_unavailable", "runtime graph provider is not wired")
        try:
            snapshot = runtime_graph_provider()
        except Exception:
            logger.exception("internal_graph: provider raised")
            return _internal_error(503, "graph_unavailable", "runtime graph snapshot failed")
        if snapshot is None:
            return _internal_error(503, "graph_unavailable", "runtime graph is unavailable")
        return JSONResponse(snapshot)

    @app.get("/internal/metrics/stream", include_in_schema=False)
    async def internal_metrics_stream(request: Request) -> Response:
        """SSE metrics stream: hello / graph / stats / turn / gap / ping (spec §6.2).

        Thin wrapper around the pure ``metrics_event_stream`` generator so the
        protocol is unit-testable without HTTP. Auth is fail-closed
        (``S2S_INTERNAL_TOKEN``), identical to the sibling /internal/* routes.
        """
        auth_error = _require_internal_token(request)
        if auth_error is not None:
            return auth_error
        last_event_id = request.headers.get("last-event-id")
        try:
            last_seq = int(last_event_id) if last_event_id else 0
        except ValueError:
            last_seq = 0
        instance_id = get_settings().get_str("runtime.instance.id") or None
        stream = metrics_event_stream(
            _metric_bus,
            runtime_graph_provider,
            last_seq,
            engine_version=_engine_version,
            instance_id=instance_id,
            boot_id=introspection.BOOT_ID,
        )
        return StreamingResponse(
            stream,
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )

    # ── Streaming KV probe 观测/配置路由（W3/W5，全部 fail-closed 鉴权）────

    @app.get("/internal/kv-probe/state", include_in_schema=False)
    async def internal_kv_probe_state(
        request: Request,
        session_id: Optional[str] = None,
        limit: int = 100,
    ) -> JSONResponse:
        """Ring/snapshot view of the process KV probe manager.

        When the manager is absent (feature default-off) this is still 200 with
        ``enabled=false`` and the built-in default config, so the console can
        render a stable empty state.
        """
        auth_error = _require_internal_token(request)
        if auth_error is not None:
            return auth_error
        from speech_to_speech.arguments_classes.streaming_kv_probe_arguments import (
            kv_probe_default_config,
        )
        from speech_to_speech.pipeline.kv_probe_manager import get_manager

        try:
            safe_limit = max(1, min(int(limit), 1000))
        except (TypeError, ValueError):
            safe_limit = 100
        manager = get_manager()
        if manager is None:
            return JSONResponse(
                {
                    "enabled": False,
                    "controls_turn_active": False,
                    "config": kv_probe_default_config(),
                    "stats": None,
                    "events": [],
                    "sessions": [],
                }
            )
        return JSONResponse(manager.snapshot(session_id=session_id, limit=safe_limit))

    @app.get("/internal/kv-probe/config", include_in_schema=False)
    async def internal_kv_probe_config_get(request: Request) -> JSONResponse:
        """Active 14-field KV probe config; pending PATCH values overlay when off."""
        auth_error = _require_internal_token(request)
        if auth_error is not None:
            return auth_error
        from speech_to_speech.arguments_classes.streaming_kv_probe_arguments import (
            kv_probe_default_config,
        )
        from speech_to_speech.pipeline.kv_probe_manager import get_manager, get_pending_config

        manager = get_manager()
        if manager is not None:
            config = manager.public_config()
        else:
            config = {**kv_probe_default_config(), **get_pending_config()}
        return JSONResponse(config)

    @app.patch("/internal/kv-probe/config", include_in_schema=False)
    async def internal_kv_probe_config_patch(request: Request) -> JSONResponse:
        """Hot-update KV probe settings (flat dict or ``{"kv_probe": {...}}``).

        With a live manager the patch is validated/applied by the manager
        (``{"applied": [...], "failed": [{"field", "reason"}]}``). With no
        manager the hot fields are persisted to the in-process pending store,
        while ``enable_streaming_kv_probe`` is reported as
        ``restart_required`` because the sidecar cannot be bootstrapped into a
        running engine through this route.
        """
        auth_error = _require_internal_token(request)
        if auth_error is not None:
            return auth_error
        try:
            raw = await request.json()
        except Exception:  # noqa: BLE001
            return _internal_error(400, "invalid_request_error", "request body must be valid JSON")
        if not isinstance(raw, dict):
            return _internal_error(400, "invalid_request_error", "request body must be a JSON object")
        nested = raw.get("kv_probe")
        flat = dict(nested) if isinstance(nested, dict) else dict(raw)

        from speech_to_speech.arguments_classes.streaming_kv_probe_arguments import KV_PROBE_FIELD_NAMES
        from speech_to_speech.pipeline.kv_probe_manager import (
            KVProbeManager,
            get_manager,
            store_pending_config,
        )

        manager = get_manager()
        if manager is not None:
            return JSONResponse(manager.apply_config_update(flat))

        applied: list[str] = []
        failed: list[dict[str, str]] = []
        pending: dict[str, Any] = {}
        for field_name, value in flat.items():
            if field_name not in KV_PROBE_FIELD_NAMES:
                failed.append({"field": str(field_name), "reason": "unknown_field"})
                continue
            if field_name == "enable_streaming_kv_probe":
                try:
                    KVProbeManager._coerce(field_name, value)
                except (TypeError, ValueError) as exc:
                    failed.append({"field": field_name, "reason": f"invalid_value:{exc}"})
                    continue
                failed.append({"field": field_name, "reason": "restart_required"})
                continue
            try:
                pending[field_name] = KVProbeManager._coerce(field_name, value)
            except (TypeError, ValueError) as exc:
                failed.append({"field": field_name, "reason": f"invalid_value:{exc}"})
                continue
            applied.append(field_name)
        if pending:
            store_pending_config(pending)
        return JSONResponse({"applied": applied, "failed": failed})

    @app.get("/internal/kv-probe/stream", include_in_schema=False)
    async def internal_kv_probe_stream(
        request: Request,
        session_id: Optional[str] = None,
    ) -> Response:
        """SSE stream of broker KV probe events: ``data: <event json>\\n\\n``."""
        auth_error = _require_internal_token(request)
        if auth_error is not None:
            return auth_error

        from speech_to_speech.pipeline.kv_probe_observability import get_probe_broker

        broker = get_probe_broker()
        queue = broker.subscribe()

        async def _event_stream() -> AsyncIterator[str]:
            try:
                yield ": connected\n\n"
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        event = queue.get_nowait()
                    except Empty:
                        await asyncio.sleep(0.25)
                        continue
                    if session_id is not None and event.get("session_id") != session_id:
                        continue
                    yield f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"
            finally:
                broker.unsubscribe(queue)

        return StreamingResponse(
            _event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )

    def _live_units(scope: Any, target: Any) -> tuple[list[PipelineUnit], JSONResponse | None]:
        """Which units a fanout reaches (spec §5.3's three scopes).

        `pool` is the enumeration rather than `service._conns`: a unit's
        `session_id` is set by `register()` and cleared when the unit is released,
        so the pool already is the list of conversations that are open right now.
        """
        live = [unit for unit in pool if unit.session is not None and unit.session.session_id]
        if scope == "all":
            return live, None
        if scope == "pipeline":
            if not isinstance(target, int) or isinstance(target, bool):
                return [], _admin_error(400, "invalid_request_error", "scope=pipeline needs an integer target")
            return [unit for unit in live if unit.index == target], None
        if scope == "session":
            if not isinstance(target, str) or not target:
                return [], _admin_error(400, "invalid_request_error", "scope=session needs a session id")
            return [unit for unit in live if unit.session.session_id == target], None
        return [], _admin_error(400, "invalid_request_error", "scope must be one of: all, pipeline, session")

    @app.post(
        "/admin/sessions/update",
        summary="热更新当前会话配置",
        description=(
            "**不重启即可修改当前已打开的会话**（Chain B）。请求体是一个 `session.update` 事件，"
            "服务端原样交给会话处理器做深合并与语种校验。\n\n"
            "* **需要鉴权**：`Authorization: Bearer <S2S_ADMIN_TOKEN>`；未配置 token 时 fail-closed 返回 503。\n"
            "* `scope`：`all`（全部会话）/ `pipeline`（指定 pipeline，需配合 `target` 为索引）/ "
            "`session`（指定会话，需配合 `target` 为 session id）。\n"
            "* **不持久化**：只影响此刻存在的连接；要让改动在重启后仍生效请改 YAML 后重启（Chain A）。\n\n"
            "```bash\ncurl -X POST http://localhost:8765/admin/sessions/update \\\n"
            "  -H \"Authorization: Bearer $S2S_ADMIN_TOKEN\" \\\n"
            "  -H \"Content-Type: application/json\" \\\n"
            "  -d '{\"scope\":\"all\",\"session\":{\"type\":\"realtime\",\"instructions\":\"你只用一句话回答\"}}'\n```"
        ),
        tags=["观测与运维"],
        response_description="更新结果",
        responses={
            200: {
                "description": "更新完成；`updated` 为成功的 session id 列表，`failed` 为失败明细。",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "updated": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                    "example": ["session_abc123"],
                                },
                                "failed": {
                                    "type": "array",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "session_id": {"type": "string"},
                                            "error": {"type": "string"},
                                        },
                                    },
                                },
                            },
                        },
                        "example": {"updated": ["session_abc123"], "failed": []},
                    }
                },
            },
            400: admin_error_response("请求体非法（JSON 错误、缺少 session 字段、scope 与 target 不匹配）。", "invalid_request_error"),
            401: admin_error_response("缺少或错误的 Bearer 令牌。", "unauthorized"),
            503: admin_error_response("未配置 `S2S_ADMIN_TOKEN`（fail-closed）。", "admin_disabled"),
        },
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "scope": {
                                    "type": "string",
                                    "enum": ["all", "pipeline", "session"],
                                    "description": "作用范围。",
                                    "example": "all",
                                },
                                "target": {
                                    "type": "string",
                                    "description": "目标：scope=pipeline 时为 pipeline 索引，scope=session 时为 session id。",
                                    "example": "0",
                                },
                                "session": {
                                    "type": "object",
                                    "description": "要合并进会话的配置，内容同 `session.update` 事件的 `session` 字段。",
                                },
                            },
                            "required": ["session"],
                        },
                        "example": {
                            "scope": "all",
                            "session": {"type": "realtime", "instructions": "你只用一句话回答"},
                        },
                    }
                },
            }
        },
    )
    async def admin_sessions_update(request: Request) -> Response:
        """Chain B (spec §5): change the sessions that are open, without a restart.

        The payload goes to `SessionHandler.handle_session_update` untouched: the
        deep merge, the language check and the `invalid_session_type` refusal stay
        in the one place that owns them. A second copy of that logic here is how
        the two drift apart.

        Nothing is persisted. A hot update reaches the connections that exist at
        this instant; a new connection reads its prompt from the YAML, so a change
        meant to survive a restart is a publish (chain A), not this.
        """
        expected = get_settings().get_str("integrations.internal.admin_token", "").strip()
        if not expected:
            # Fail closed: an unset token must never mean "no authentication".
            return _admin_error(503, "admin_disabled", "S2S_ADMIN_TOKEN is not configured on this service")
        if not hmac.compare_digest(_admin_bearer(request).encode(), expected.encode()):
            return _admin_error(401, "unauthorized", "a valid Bearer token is required")

        try:
            body = await request.json()
        except ValueError:
            return _admin_error(400, "invalid_request_error", "body must be a JSON object")
        if not isinstance(body, dict):
            return _admin_error(400, "invalid_request_error", "body must be a JSON object")

        payload = body.get("session")
        if not isinstance(payload, dict) or not payload:
            return _admin_error(400, "invalid_request_error", "session must be a non-empty object")
        try:
            # `type` is the union's only discriminator, so a partial session (which
            # is what a console sends) has to be labelled before it can be parsed.
            # A caller that says `transcription` keeps it and gets the handler's
            # own `invalid_session_type` refusal below.
            event = SessionUpdateEvent.model_validate(
                {"type": "session.update", "session": {"type": "realtime", **payload}}
            )
        except ValidationError as exc:
            return _admin_error(
                400,
                "invalid_request_error",
                f"session does not match the realtime schema ({exc.error_count()} field error(s))",
            )

        targets, refusal = _live_units(body.get("scope", "all"), body.get("target"))
        if refusal is not None:
            return refusal

        updated: list[str] = []
        failed: list[dict[str, str]] = []
        for unit in targets:
            sess = unit.session
            # _live_units filtered on these; a release can still land between the
            # enumeration and this line.
            if sess is None or not sess.session_id:
                continue
            try:
                error = unit.service.session.handle_session_update(sess.session_id, event)
            except KeyError:
                failed.append({"session_id": sess.session_id, "error": "session_gone"})
                continue
            if error is not None:
                failed.append({"session_id": sess.session_id, "error": error.error.type})
                continue
            updated.append(sess.session_id)
            if sess.transport is not None:
                # The client's copy of the session is stale now; tell it, the same
                # way a client-initiated `session.update` does.
                try:
                    await sess.transport.send_events([unit.service.build_session_updated(sess.session_id)])
                except Exception as exc:
                    logger.warning(f"session.updated undelivered to {sess.session_id}: {exc}")

        logger.info(f"hot update {body.get('scope', 'all')}: {len(updated)} updated, {len(failed)} failed")
        return JSONResponse(content={"updated": updated, "failed": failed})

    @app.post(
        "/v1/realtime/calls",
        status_code=201,
        summary="WebRTC 通话建立（SDP 握手）",
        description=(
            "**WebRTC 方式的实时通话入口**（OpenAI Realtime GA `calls` 接口语义）。\n\n"
            "客户端以 `Content-Type: application/sdp` POST 一个 SDP offer，服务端返回 SDP answer；"
            "随后音频走 WebRTC 媒体轨道，事件走 `oai-events` DataChannel，"
            "**JSON 协议与 WebSocket 通道完全一致**。\n\n"
            "* 需要安装 webrtc 扩展：`pip install 'speech-to-speech[webrtc]'`，否则返回 501。\n"
            "* `Content-Type` 不是 `application/sdp` 返回 415。\n"
            "* 实例槽位占满返回 503 `session_limit_reached`。\n"
            "* 响应 `Location` 头给出挂断地址：`DELETE /v1/realtime/calls/{call_id}`。\n\n"
            "* 成功返回 **201**，响应体是 SDP answer（`application/sdp`）。\n\n"
            "```bash\ncurl -X POST http://localhost:8765/v1/realtime/calls \\\n"
            "  -H \"Content-Type: application/sdp\" \\\n"
            "  --data-binary @offer.sdp \\\n"
            "  -D headers.txt -o answer.sdp\n\n"
            "# 挂断\ncurl -X DELETE http://localhost:8765/v1/realtime/calls/<call_id> \\\n"
            "  -H \"Authorization: Bearer $S2S_ADMIN_TOKEN\"\n```"
        ),
        tags=["实时对话"],
        response_description="SDP answer",
        responses={
            201: {
                "description": "SDP answer；`Location` 头给出挂断地址。",
                "content": {"application/sdp": {"schema": {"type": "string", "format": "binary"}}},
                "headers": {
                    "Location": {
                        "description": "挂断地址 `DELETE /v1/realtime/calls/{call_id}`。",
                        "schema": {"type": "string", "example": "/v1/realtime/calls/call_abc123"},
                    }
                },
            },
            400: {"description": "SDP offer 无法协商（`text/plain`）。"},
            415: {"description": "Content-Type 不是 application/sdp（`text/plain`）。"},
            500: {"description": "WebRTC 会话建立失败（`text/plain`）。"},
            501: {"description": "未安装 webrtc 扩展（`text/plain`）。"},
            503: {
                "description": "所有实例槽位已被占用；返回 OpenAI 兼容的 error 事件（`session_limit_reached`）。",
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "properties": {
                                "type": {"type": "string", "example": "error"},
                                "error": {
                                    "type": "object",
                                    "properties": {
                                        "message": {"type": "string"},
                                        "type": {"type": "string", "example": "session_limit_reached"},
                                    },
                                },
                                "event_id": {"type": "string"},
                            },
                        }
                    }
                },
            },
        },
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    "application/sdp": {
                        "schema": {"type": "string", "format": "binary"},
                        "example": "v=0\r\no=- 0 0 IN IP4 127.0.0.1\r\ns=-\r\nt=0 0\r\nm=audio 9 UDP/TLS/RTP/SAVPF 111\r\n",
                    }
                },
            }
        },
    )
    async def webrtc_calls_endpoint(request: Request) -> Response:
        """WebRTC SDP handshake (OpenAI GA Realtime 'calls' endpoint).

        The client POSTs an SDP offer with Content-Type: application/sdp and
        receives an SDP answer. Audio then flows over WebRTC media tracks;
        events flow over the 'oai-events' data channel using the same JSON
        protocol as the WebSocket transport.
        """
        if not WEBRTC_AVAILABLE:
            return Response(
                content="WebRTC support requires the 'webrtc' extra: pip install 'speech-to-speech[webrtc]'",
                status_code=501,
                media_type="text/plain",
            )

        if "application/sdp" not in request.headers.get("content-type", ""):
            return Response(
                content="Content-Type must be application/sdp",
                status_code=415,
                media_type="text/plain",
            )
        offer_sdp = (await request.body()).decode("utf-8")

        # Claim with a placeholder transport; the send loop tolerates a
        # transport-less snapshot until the session object below is attached.
        unit = _claim_unit(None)
        if unit is None:
            logger.warning(f"Rejected WebRTC offer: all {len(pool)} pipeline slots in use")
            return Response(
                content=build_error_event(
                    f"All {len(pool)} session slots are in use. Disconnect an existing client first.",
                    error_type="session_limit_reached",
                ).model_dump_json(),
                status_code=503,
                media_type="application/json",
            )

        pipeline_log_ctx.set(unit.index)
        try:
            session_id = unit.service.register()
            assert unit.session is not None
            unit.session.session_id = session_id
            logger.info(f"WebRTC client claiming pipeline {unit.index} (session {session_id})")

            # Defensive: drain edge queues and reset events so stale data from a
            # previous session that survived SESSION_END propagation doesn't leak.
            _clean_unit(unit)
        except Exception as e:  # noqa: BLE001
            logger.error(f"WebRTC call setup failed (pipeline {unit.index}): {type(e).__name__}: {e}")
            # No transport or drain task exists yet, so undoing the claim
            # directly is the whole release.
            unit.session = None
            return Response(content="WebRTC session setup failed", status_code=500, media_type="text/plain")

        released = False

        def _on_closed() -> None:
            # close() is idempotent but can be reached from several aiortc
            # callbacks; release the unit exactly once.
            nonlocal released
            if released:
                return
            released = True
            logger.info(f"WebRTC client {session_id} disconnected from pipeline {unit.index}")
            _release_session(unit, session_id)

        async def _on_client_event(raw: dict[str, Any]) -> None:
            assert session is not None  # callbacks only fire after setup()
            await _dispatch_client_event(unit, session_id, raw, session, transport_kind="webrtc")

        def _on_audio(pcm: bytes) -> None:
            chunks = unit.service.append_pcm(session_id, pcm, PIPELINE_SAMPLE_RATE)
            if not chunks:
                return
            rt_cfg = unit.service._state(session_id).runtime_config
            for chunk in chunks:
                unit.input_queue.put((chunk, rt_cfg))

        async def _on_open() -> None:
            assert session is not None  # callbacks only fire after setup()
            await session.send_events([unit.service.build_session_created(session_id)])
            logger.info(f"WebRTC session.created sent (session {session_id})")

        # Any failure between the claim above and a successful negotiate()
        # must release the unit, or it stays occupied forever with no peer
        # attached — the connect watchdog only exists once negotiate() ran.
        session = None
        try:
            config = rtc_configuration_from_env()
            pc = RTCPeerConnection(configuration=config) if config is not None else RTCPeerConnection()
            session = WebRTCSession(
                pc,
                on_client_event=_on_client_event,
                on_audio=_on_audio,
                on_open=_on_open,
                on_closed=_on_closed,
            )
            session.setup()
            unit.session.transport = session
        except Exception as e:  # noqa: BLE001
            logger.error(f"WebRTC session setup failed (session {session_id}): {type(e).__name__}: {e}")
            if session is not None:
                await session.close()  # fires _on_closed → _release_session
            else:
                _on_closed()
            return Response(content="WebRTC session setup failed", status_code=500, media_type="text/plain")

        try:
            answer_sdp = await session.negotiate(offer_sdp)
        except Exception as e:  # noqa: BLE001
            logger.error(f"WebRTC negotiation failed (session {session_id}): {type(e).__name__}: {e}")
            await session.close()
            return Response(content="Invalid SDP offer", status_code=400, media_type="text/plain")

        logger.info(f"WebRTC SDP answer returned (session {session_id})")
        return Response(
            content=answer_sdp,
            status_code=201,
            media_type="application/sdp",
            headers={"Location": f"/v1/realtime/calls/{session_id}"},
        )

    @app.delete(
        "/v1/realtime/calls/{call_id}",
        summary="挂断 WebRTC 通话",
        description=(
            "挂断指定的 WebRTC 通话（`POST /v1/realtime/calls` 响应 `Location` 头给出的地址）。\n\n"
            "* **需要鉴权**：`Authorization: Bearer <S2S_ADMIN_TOKEN>`；未配置时 fail-closed 返回 503。\n"
            "* `call_id` 是可猜测的，因此挂断同样要求管理员令牌，避免任意断他人通话。\n\n"
            "```bash\ncurl -X DELETE http://localhost:8765/v1/realtime/calls/<call_id> \\\n"
            "  -H \"Authorization: Bearer $S2S_ADMIN_TOKEN\"\n```"
        ),
        tags=["实时对话"],
        response_description="挂断结果",
        responses={
            200: {"description": "通话已挂断（响应体为空）。", "content": {"application/json": {"schema": {"type": "object"}}}},
            401: admin_error_response("缺少或错误的 Bearer 令牌。", "unauthorized"),
            404: {"description": "找不到该 call id（`text/plain`）。"},
            503: admin_error_response("未配置 `S2S_ADMIN_TOKEN`（fail-closed）。", "admin_disabled"),
        },
    )
    async def webrtc_hangup_endpoint(call_id: str, request: Request) -> Response:
        """Hang up a WebRTC call — the Location URL advertised by the POST above.

        P1.6: same fail-closed admin token check as /admin/sessions/update; the
        call id is guessable, so an unauthenticated hangup lets anyone drop
        someone else's call.
        """
        expected = get_settings().get_str("integrations.internal.admin_token", "").strip()
        if not expected:
            return _admin_error(503, "admin_disabled", "S2S_ADMIN_TOKEN is not configured on this service")
        if not hmac.compare_digest(_admin_bearer(request).encode(), expected.encode()):
            return _admin_error(401, "unauthorized", "a valid Bearer token is required")
        for unit in pool:
            session = unit.session
            if (
                session is None
                or session.session_id != call_id
                or session.released_at is not None
                or session.transport is None
                or session.transport.kind != "webrtc"
            ):
                continue
            logger.info(f"WebRTC call {call_id} hung up via DELETE (pipeline {unit.index})")
            # close() fires the session's on_closed callback, which releases
            # the unit exactly once (idempotent with aiortc's own callbacks).
            await session.transport.close()
            return Response(status_code=200)
        return Response(content="Unknown call", status_code=404, media_type="text/plain")

    async def _send_loop_for(unit: PipelineUnit) -> None:
        """Per-pipeline send loop. Waits on output signals and forwards queued
        items to the transport currently attached via unit.session.

        Per-session scratch (pending_output_item) lives on SessionState, so it
        disappears together with the transport when the session is released —
        no stale sentinel can leak into the next claim.
        """
        pipeline_log_ctx.set(unit.index)
        # Bind the wakeup signal to this loop, then clear any stale signal
        # before draining so an item arriving during the drain re-sets it.
        unit.output_signal.bind_loop(asyncio.get_running_loop())
        while not stop_event.is_set():
            unit.output_signal.clear()
            try:
                # Snapshot the session once per iteration; if the route releases the
                # unit mid-iteration, we continue against the prior snapshot which is
                # consistent (its transport is still valid until close() returns).
                session = unit.session
                transport = session.transport if session is not None else None
                session_id = session.session_id if session is not None else None

                # Text events first (speech_started cancels active response).
                try:
                    text_msg = None
                    parked_index = None
                    if session is not None and session_id is not None:
                        for index, pending in enumerate(session.pending_text_output_items):
                            if not _output_is_held(unit, session_id, pending):
                                text_msg = session.pending_text_output_items.pop(index)
                                parked_index = index
                                break
                    if text_msg is None:
                        text_msg = unit.text_output_queue.get_nowait()

                    if session is not None and session_id is not None and _output_is_held(unit, session_id, text_msg):
                        # Response-dependent side-channel events share the same
                        # exposure barrier as audio/output events. In particular,
                        # an early tool call must never overtake response.created.
                        # Unlike the serial output hold, this list does not stall
                        # the origin response whose completion enables the claim,
                        # or speech events while resumed speech is checked.
                        # Keep its history private; a prefetch claim or the
                        # later dispatch writes it before anything is exposed.
                        unit.service.history.hold(session_id, text_msg)
                        session.pending_text_output_items.append(text_msg)
                        text_msg = None
                    if text_msg is None:
                        raise Empty
                    if isinstance(text_msg, AssistantToolCallReadyEvent):
                        generation = text_msg.cancel_generation
                        response_key = text_msg.response_key
                        if _generation_is_discardable(unit, generation):
                            continue
                        if session_id is not None and _response_key_is_obsolete(unit, session_id, response_key):
                            _discard_obsolete_response_key(unit, session_id, response_key)
                            continue
                    is_speech_start = isinstance(text_msg, SpeechStartedEvent)

                    was_in_response = False
                    was_response_pending = False
                    if is_speech_start and session_id:
                        st = unit.service._state(session_id)
                        was_in_response = st.in_response
                        was_response_pending = st.response_pending

                    events: list[Any] = []
                    if (
                        transport is not None
                        and isinstance(text_msg, PipelineEvent)
                        and session is not None
                        and session_id
                    ):
                        try:
                            events = unit.service.dispatch_pipeline_event(session_id, text_msg)
                        except TurnOutputHeld:
                            # Resumed speech started after the hold check. Park
                            # the event again in its original place.
                            pending_items = session.pending_text_output_items
                            pending_items.insert(len(pending_items) if parked_index is None else parked_index, text_msg)
                            events = []

                    interrupt_enabled = False
                    if isinstance(text_msg, SpeechStartedEvent) and session_id:
                        active_cfg = unit.service._state(session_id).runtime_config
                        interrupt_enabled = text_msg.interrupt_response and (
                            active_cfg is None or active_cfg.interrupt_response_enabled
                        )
                        if interrupt_enabled and transport is not None:
                            # Flush even when no response is active: the client
                            # can still hold unplayed audio from a response whose
                            # done-sentinel was already observed —
                            # finish_response() runs on the sentinel, not when
                            # playback completes. WebSocket only estimates it.
                            # Cut history before speech_started goes out, so a
                            # client that retrieves the reply sees the cut. An
                            # interrupted reply has already ended: dispatching
                            # SpeechStartedEvent ran on_speech_started, which
                            # finished it as cancelled, so the cut is not
                            # skipped as in-progress output.
                            unit.service.truncate_unplayed_audio(session_id, transport.discard_pending_audio())

                    if events and transport is not None:
                        await transport.send_events(events)

                    if isinstance(text_msg, SpeechStartedEvent) and session_id:
                        if was_in_response or was_response_pending:
                            if interrupt_enabled:
                                # M5 §6.3: mark the swimlane scissors where
                                # user speech cuts an in-progress response.
                                from speech_to_speech.pipeline.observe.hooks import emit_turn_frame

                                _barge_st = unit.service._state(session_id)
                                emit_turn_frame(
                                    {
                                        "kind": "barge_in",
                                        "conn_id": session_id,
                                        "response_key": _barge_st.current_response_key,
                                    }
                                )
                                unit.cancel_scope.cancel()
                                unit.service.close_pending_responses(session_id)
                                _flush_queue(unit.text_prompt_queue, preserve=_keep_pipeline_control)
                                _flush_queue(unit.output_queue, preserve=_keep_cancel_bookkeeping)
                                _flush_queue(unit.text_output_queue, preserve=_keep_user_text_event)
                                if unit.response_playing.is_set():
                                    unit.response_playing.clear()
                                logger.info(
                                    "Pipeline %d: speech during %s: cancelled, queue flushed",
                                    unit.index,
                                    "response" if was_in_response else "pending response",
                                )
                            else:
                                logger.info(
                                    f"Pipeline {unit.index}: speech during response: interrupt_response disabled, ignoring"
                                )
                except Empty:
                    pass

                # A failed transcription can become final when its reopen grace
                # expires, even if no later turn or assistant output arrives.
                if transport is not None and session_id and session is not None and session.released_at is None:
                    settled_input = unit.service.audio.resolve_input_terminals(session_id)
                    if settled_input:
                        await transport.send_events(settled_input)

                try:
                    if session is not None and session.pending_output_item is not None:
                        audio_chunk = session.pending_output_item
                        session.pending_output_item = None
                    else:
                        audio_chunk = unit.output_queue.get_nowait()

                    if (
                        session is not None
                        and session_id is not None
                        and _output_is_held(unit, session_id, audio_chunk)
                    ):
                        # Generation and TTS may complete before the client sends
                        # response.create, or before response.created finishes
                        # sending. Keep every lifecycle event private until the
                        # response is publicly announced and its turn has settled.
                        unit.service.history.hold(session_id, audio_chunk)
                        session.pending_output_item = audio_chunk
                        # Re-check after the hold retry (or sooner on new output);
                        # a bare continue would busy-spin on the same item (#692).
                        await _wait_for_pipeline_output(unit)
                        continue

                    if isinstance(audio_chunk, TokenUsageEvent):
                        if transport is not None and session_id is not None:
                            await transport.send_events(unit.service.dispatch_pipeline_event(session_id, audio_chunk))
                        continue

                    if isinstance(audio_chunk, _RESPONSE_PIPELINE_EVENTS):
                        generation = getattr(audio_chunk, "cancel_generation", None)
                        response_key = _response_event_key(audio_chunk)
                        if _generation_is_discardable(unit, generation):
                            continue
                        if session_id is not None and _response_key_is_obsolete(unit, session_id, response_key):
                            _discard_obsolete_response_key(unit, session_id, response_key)
                            continue
                        if transport is not None and session is not None and session_id is not None:
                            try:
                                events = unit.service.dispatch_pipeline_event(session_id, audio_chunk)
                            except TurnOutputHeld:
                                # Resumed speech started after the hold check.
                                session.pending_output_item = audio_chunk
                                await _wait_for_pipeline_output(unit)
                                continue
                            await transport.send_events(events)
                        continue

                    if _is_pipeline_end(audio_chunk):
                        if transport is not None and session_id:
                            await transport.send_events(unit.service.finish_response(session_id))
                        break

                    if _is_audio_done(audio_chunk):
                        audio_generation = _audio_generation(audio_chunk)
                        response_key = _audio_response_key(audio_chunk)
                        if _audio_cleanup_only(audio_chunk):
                            if response_key is None:
                                logger.warning("Ignoring unkeyed stale response cleanup terminal")
                                continue
                            cleaned_active_response = False
                            if session_id:
                                st = unit.service._state(session_id)
                                if st.in_response and st.current_response_key in (None, response_key):
                                    cleaned_active_response = True
                                    events = unit.service.finish_response(
                                        session_id,
                                        status="cancelled",
                                        response_key=response_key,
                                    )
                                    if transport is not None and events:
                                        await transport.send_events(events)
                                else:
                                    unit.service.close_response_key(session_id, response_key)
                                if cleaned_active_response:
                                    unit.response_playing.clear()
                                if not (st.in_response or st.response_pending):
                                    unit.should_listen.set()
                            unit.cancel_scope.response_done(audio_generation)
                            logger.info(
                                "Pipeline %d: stale response lifecycle cleaned up",
                                unit.index,
                            )
                            continue
                        if audio_generation is not None and unit.cancel_scope.is_stale(audio_generation):
                            if session_id:
                                unit.service.close_response_key(session_id, response_key)
                            unit.cancel_scope.response_done(audio_generation)
                            unit.should_listen.set()
                            logger.info(f"Pipeline {unit.index}: stale response complete, listening re-enabled")
                            continue
                        if session_id is not None and _response_key_is_obsolete(unit, session_id, response_key):
                            _discard_obsolete_response_key(unit, session_id, response_key)
                            continue
                        if transport is not None and session_id:
                            await transport.send_events(
                                unit.service.finish_response(session_id, response_key=response_key)
                            )
                        if session_id:
                            unit.service._state(session_id).clear_pending_response(response_key)
                        unit.response_playing.clear()
                        unit.cancel_scope.response_done(audio_generation)
                        unit.should_listen.set()
                        logger.info(f"Pipeline {unit.index}: response complete, listening re-enabled")
                        continue

                    # SESSION_END travels from input_queue through every handler to
                    # output_queue. Observing it here means the chain has fully reset;
                    # signal the release path so it can clear unit.session. A tag from
                    # another session means the emitting session was force-released —
                    # its late SESSION_END must not stand in for this session's drain.
                    if is_control_message(audio_chunk, SESSION_END.kind):
                        chunk_session_id = getattr(audio_chunk, "session_id", None)
                        if session is not None and chunk_session_id in (None, session.session_id):
                            session.drained.set()
                            logger.debug(f"Pipeline {unit.index}: SESSION_END drained")
                        continue

                    if is_control_message(audio_chunk):
                        continue

                    if _should_discard_audio(unit, audio_chunk):
                        continue

                    response_key = _audio_response_key(audio_chunk)
                    if session_id is not None and _response_key_is_obsolete(unit, session_id, response_key):
                        _discard_obsolete_response_key(unit, session_id, response_key)
                        continue

                    audio_generation = _audio_generation(audio_chunk)
                    visemes = audio_chunk.visemes if isinstance(audio_chunk, AudioOutput) else []
                    audio_chunk = _to_audio_bytes(audio_chunk)

                    audio_batch = bytearray(audio_chunk)
                    while len(audio_batch) < MAX_AUDIO_BATCH_BYTES:
                        try:
                            next_chunk = unit.output_queue.get_nowait()
                        except Empty:
                            break

                        if (
                            _is_pipeline_end(next_chunk)
                            or _is_audio_done(next_chunk)
                            or isinstance(next_chunk, PipelineEvent)
                            or (isinstance(next_chunk, AudioOutput) and bool(next_chunk.visemes))
                            or is_control_message(next_chunk, SESSION_END.kind)
                        ):
                            # Only stash if we still have a session; otherwise drop it.
                            if session is not None:
                                session.pending_output_item = next_chunk
                            break

                        if _should_discard_audio(unit, next_chunk):
                            continue

                        if _audio_response_key(next_chunk) != response_key:
                            if session is not None:
                                session.pending_output_item = next_chunk
                            break

                        next_audio = _to_audio_bytes(next_chunk)
                        if len(audio_batch) + len(next_audio) > MAX_AUDIO_BATCH_BYTES:
                            if session is not None:
                                session.pending_output_item = next_chunk
                            break
                        audio_batch.extend(next_audio)

                    if not unit.response_playing.is_set():
                        unit.response_playing.set()
                        unit.should_listen.set()

                    if transport is not None and session_id:
                        if visemes:
                            response_id, item_id, output_index, events = unit.service.begin_audio_output(
                                session_id,
                                response_key,
                            )
                            events.append(
                                SpeechToSpeechVisemesEvent(
                                    event_id=unit.service._next_event_id(),
                                    response_id=response_id,
                                    item_id=item_id,
                                    output_index=output_index,
                                    visemes=visemes,
                                )
                            )
                            await transport.send_events(events)
                            # Sending metadata yields to cancellation and session
                            # release. Never reopen that response with stale audio.
                            if (
                                session is None
                                or unit.session is not session
                                or session.released_at is not None
                                or session.transport is not transport
                                or _generation_is_discardable(unit, audio_generation)
                                or unit.service._state(session_id).current_response_id != response_id
                            ):
                                continue
                        await transport.send_audio_chunk(
                            unit.service,
                            session_id,
                            bytes(audio_batch),
                            response_key,
                        )
                except Empty:
                    pass

                await _wait_for_pipeline_output(unit)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Pipeline {unit.index} send loop error: {e}")
                await asyncio.sleep(0.1)

    return app
