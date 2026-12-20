"""Explicit configured construction and lifecycle. Construction can load models."""

from __future__ import annotations

import asyncio
import logging
import signal
from copy import deepcopy
from dataclasses import fields
from ipaddress import ip_address
from threading import Event, RLock, Thread, current_thread
from time import monotonic
from typing import TYPE_CHECKING, Any, Literal

from speech_to_speech.agent_integration import AgentOptions
from speech_to_speech.config import ConfigurationError, ResolvedConfig
from speech_to_speech.console_integration import (
    ConsoleAttachment,
    ConsoleOptions,
    StartupError,
    attachment_for_runtime,
)

if TYPE_CHECKING:
    from speech_to_speech.api.openai_realtime.audio_client import RealtimeAudioClientConfig
    from speech_to_speech.api.openai_realtime.pipeline_unit import PipelineUnit
    from speech_to_speech.s2s_pipeline import ParsedArguments

logger = logging.getLogger(__name__)
_JOIN_TIMEOUT_S = 5.0


class ConfiguredRuntimeError(RuntimeError):
    """A runtime error that does not include provider diagnostics or credentials."""


def _explicit(config: ResolvedConfig, *path: str) -> bool:
    return config.sources.get(path, "default") != "default"


def _cleanup(resource: Any) -> None:
    try:
        cleanup = getattr(resource, "cleanup", None) or getattr(resource, "reset", None)
        if cleanup is None and hasattr(resource, "diarizer"):
            cleanup = resource.diarizer.reset
        if cleanup is not None:
            cleanup()
    except Exception:
        logger.warning("Configured resource cleanup failed")


def _validate_counts(config: ResolvedConfig) -> None:
    if not config.pipelines:
        raise ConfigurationError("Select at least one pipeline definition.")
    for pipeline in config.pipelines.values():
        if type(pipeline.num_pipelines) is not int or pipeline.num_pipelines < 1:
            raise ConfigurationError("Use positive integer pipeline instance counts.")


def _adapt(config: ResolvedConfig) -> dict[str, ParsedArguments]:
    from speech_to_speech import s2s_pipeline as pipeline_module
    from speech_to_speech.arguments_classes.local_audio_arguments import LocalAudioArguments
    from speech_to_speech.arguments_classes.module_arguments import ModuleArguments
    from speech_to_speech.arguments_classes.realtime_server_arguments import RealtimeServerArguments
    from speech_to_speech.arguments_classes.streaming_kv_probe_arguments import StreamingKVProbeArguments
    from speech_to_speech.arguments_classes.vad_arguments import VADHandlerArguments
    from speech_to_speech.backend_registry import LLM_BACKENDS, STT_BACKENDS, TTS_BACKENDS, BackendSelection

    adapted = {}
    for name, pipeline in config.pipelines.items():
        options = deepcopy(pipeline.options)
        preset = (
            pipeline_module._mac_preset_defaults(pipeline.stages["llm"].backend)
            if options.get("mac_optimal_settings")
            else {}
        )
        for key, value in preset.items():
            if key in options and not _explicit(config, "pipelines", name, "options", key):
                options[key] = value
        options.update(
            stt=pipeline.stages["stt"].backend,
            llm_backend=pipeline.stages["llm"].backend,
            tts=pipeline.stages["tts"].backend,
            num_pipelines=pipeline.num_pipelines,
            log_level=config.runtime.get("log_level", "info"),
            log_transcripts=config.runtime.get("log_transcripts", False),
            torch_num_threads=config.runtime.get("torch_num_threads"),
        )
        if options.get("diarization") and options.get("diarization_model_name") is None:
            options["diarization_model_name"] = "nvidia/Nemotron-3-Diarization"
        selections = {}
        for kind, registry in (("stt", STT_BACKENDS), ("llm", LLM_BACKENDS), ("tts", TTS_BACKENDS)):
            stage = pipeline.stages[kind]
            spec = registry[stage.backend]
            settings = deepcopy(stage.settings)
            for key in {field.name for field in fields(spec.config_type)} & preset.keys():
                if not _explicit(config, "blocks", stage.block_id, "settings", key):
                    settings[key] = deepcopy(preset[key])
            selections[kind] = BackendSelection(spec, spec.normalize(spec.config_type(**settings)))
        kv_probe_settings = deepcopy(getattr(pipeline, "kv_probe", None) or {})
        kv_probe_kwargs = StreamingKVProbeArguments(**kv_probe_settings) if kv_probe_settings else None
        args = pipeline_module.ParsedArguments(
            module_kwargs=ModuleArguments(**options),
            realtime_server_kwargs=RealtimeServerArguments(**deepcopy(config.runtime.get("server", {}))),
            local_audio_kwargs=LocalAudioArguments(),
            vad_handler_kwargs=VADHandlerArguments(**deepcopy(pipeline.stages["vad"].settings)),
            stt_backend=selections["stt"],
            llm_backend=selections["llm"],
            tts_backend=selections["tts"],
            kv_probe_kwargs=kv_probe_kwargs,
        )
        try:
            pipeline_module.prepare_all_args(args)
        except ValueError:
            raise ConfigurationError("The selected pipeline settings are incompatible.") from None
        adapted[name] = args
    if pipeline_module.platform == "darwin" and sum(p.num_pipelines for p in config.pipelines.values()) > 1:
        for args in adapted.values():
            args.module_kwargs.enable_live_transcription = False
    return adapted


def build_configured_client(config: ResolvedConfig, *, local: bool = False) -> RealtimeAudioClientConfig:
    """Build independent packaged client settings and load explicitly selected tools."""
    from speech_to_speech.api.openai_realtime.audio_client import (
        RealtimeAudioClientConfig,
        build_session_update,
        load_realtime_tool_module,
    )

    settings = deepcopy(config.client or {})
    module = settings.pop("tool_module", None)
    process_explicit = _explicit(config, "runtime", "log_transcripts")
    client_explicit = _explicit(config, "runtime", "client", "log_transcripts")
    process_log = config.runtime.get("log_transcripts", False)
    if process_explicit and client_explicit and settings.get("log_transcripts", False) != process_log:
        raise ConfigurationError("Process and client transcript settings must agree.")
    if process_explicit or not client_explicit:
        settings["log_transcripts"] = process_log
    if module and _explicit(config, "runtime", "client", "tools"):
        raise ConfigurationError("Use either a tool module or explicit client tools.")
    if local:
        if len(config.pipelines) != 1:
            raise ConfigurationError("Local startup requires exactly one pipeline definition.")
        server = config.runtime.get("server", {})
        host = server.get("host", "127.0.0.1")
        try:
            loopback = host == "localhost" or ip_address(host).is_loopback
        except ValueError:
            loopback = False
        if _explicit(config, "runtime", "server", "host") and not loopback:
            raise ConfigurationError("Local startup requires a loopback server host.")
        url = f"ws://127.0.0.1:{server.get('port', 8765)}/v1/realtime"
        if _explicit(config, "runtime", "client", "url") and settings.get("url") != url:
            raise ConfigurationError("Local client URL must match the loopback server port.")
        settings["url"] = url
        if not _explicit(config, "runtime", "client", "playback_buffer_ms"):
            pipeline = next(iter(config.pipelines.values()))
            settings["playback_buffer_ms"] = 196.0 if pipeline.stages["tts"].backend == "openai" else 0.0
    if module:
        tools, executor, create_response = load_realtime_tool_module(module)
        settings.update(tools=tools, tool_executor=executor)
        if not _explicit(config, "runtime", "client", "tool_response_create"):
            settings["tool_response_create"] = create_response
    try:
        client = RealtimeAudioClientConfig(**settings)
        build_session_update(client)
    except ValueError:
        raise ConfigurationError("Invalid packaged client settings or tool contract.") from None
    return client


class ConfiguredRuntime:
    """Own named worker pools and optional server/client resources without installing signals.

    Running means managed threads have started. It does not indicate listener readiness.
    """

    def __init__(self, stop_event: Event) -> None:
        self.pools: dict[str, list[PipelineUnit]] = {}
        self.server: Any = None
        self.client: Any = None
        self.state = "constructed"
        self._caller_stop = stop_event
        self._stop = Event()
        self._events: list[Event] = []
        self._resources: list[Any] = []
        self._handlers: list[Any] = []
        self._threads: list[Thread] = []
        self._started: set[int] = set()
        self._monitor: Thread | None = None
        self._failure: str | None = None
        self._lock = RLock()

    def _signal_stop(self) -> None:
        self._stop.set()
        for event in self._events:
            event.set()

    def _run(self, handler: Any) -> None:
        try:
            if handler is self.client:
                from speech_to_speech.api.openai_realtime.audio_client import listen_and_play_realtime

                asyncio.run(listen_and_play_realtime(handler.config, stop_event=handler.stop_event))
            else:
                handler.run()
        except BaseException as exc:
            # The error contract keeps provider diagnostics (endpoints, credentials) out of
            # logs and out of ConfiguredRuntimeError, so only the handler and exception type
            # names are logged here; the full cause traceback stays available at DEBUG.
            logger.error("Configured handler %s failed: %s", type(handler).__name__, type(exc).__name__)
            logger.debug("Configured handler failure details", exc_info=True)
            self._failure = "A configured worker, listener, or client failed."
            self._signal_stop()
        finally:
            if handler is self.server or handler is self.client:
                self._signal_stop()

    def _watch(self) -> None:
        while not self._stop.wait(0.05):
            if self._caller_stop.is_set() or any(event.is_set() for event in self._events):
                self._signal_stop()

    def start(self) -> None:
        with self._lock:
            if self.state == "running":
                return
            if self.state != "constructed":
                raise ConfiguredRuntimeError("A stopped or failed configured runtime cannot restart.")
            if self._caller_stop.is_set():
                self.stop()
                return
            try:
                for handler in self._handlers:
                    if self._stop.is_set():
                        raise ConfiguredRuntimeError("Configured startup stopped before completion.")
                    self._start_handler(handler)
                monitor = Thread(target=self._watch, daemon=True)
                monitor.start()
                self._monitor = monitor
                self.state = "running"
            except BaseException:
                self._failure = "Configured thread startup failed."
                self.stop()
                raise ConfiguredRuntimeError(self._failure) from None

    def _start_handler(self, handler: Any) -> None:
        thread = Thread(target=self._run, args=(handler,))
        thread.start()
        self._threads.append(thread)
        self._started.add(id(handler))

    def launch(self, handler: Any) -> None:
        """Start a handler that joins a running pipeline (a rebuilt stage).

        The thread enters the same bookkeeping as startup threads, so stop() joins it.
        """
        with self._lock:
            if self.state != "running":
                raise ConfiguredRuntimeError("A rebuilt handler can only start on a running configured runtime.")
            if self._stop.is_set():
                raise ConfiguredRuntimeError("Configured runtime is stopping; rebuilt handler not started.")
            self._start_handler(handler)

    def stop(self) -> None:
        with self._lock:
            if self.state in {"stopped", "failed"}:
                return
            self.state = "stopping"
            self._signal_stop()
            deadline = monotonic() + _JOIN_TIMEOUT_S
            for thread in self._threads:
                if thread is not current_thread():
                    thread.join(max(0.0, deadline - monotonic()))
            if self._monitor is not None and self._monitor is not current_thread():
                self._monitor.join(max(0.0, deadline - monotonic()))
            survivors = sum(thread.is_alive() for thread in self._threads)
            if self._monitor is not None and self._monitor.is_alive():
                survivors += 1
            if survivors:
                logger.warning("Configured shutdown has %d surviving threads", survivors)
                raise ConfiguredRuntimeError("Configured shutdown has threads still running.")
            for resource in reversed(self._resources):
                if id(resource) not in self._started:
                    _cleanup(resource)
            self.pools.clear()
            self.server = self.client = None
            self._resources.clear()
            self._handlers.clear()
            self._threads.clear()
            self._started.clear()
            self._events.clear()
            self._monitor = None
            self.state = "failed" if self._failure else "stopped"

    def wait(self) -> None:
        if self.state == "constructed":
            return
        while self.state == "running" and any(thread.is_alive() for thread in self._threads):
            if self._caller_stop.wait(0.05) or self._stop.is_set():
                break
        self.stop()
        if self._failure:
            raise ConfiguredRuntimeError(self._failure)


def build_configured_runtime(config: ResolvedConfig, stop_event: Event) -> ConfiguredRuntime:
    """Construct independent named workers. Models can initialize before start()."""
    _validate_counts(config)
    return _build_runtime(_adapt(config), stop_event)


def _build_runtime(arguments: dict[str, ParsedArguments], stop_event: Event) -> ConfiguredRuntime:
    from speech_to_speech.s2s_pipeline import _build_pipeline_unit

    result = ConfiguredRuntime(stop_event)
    index = 0
    try:
        for name, args in arguments.items():
            event = Event()
            result._events.append(event)
            result.pools[name] = []
            for _ in range(args.module_kwargs.num_pipelines):
                unit = _build_pipeline_unit(
                    index=index,
                    stop_event=event,
                    module_kwargs=deepcopy(args.module_kwargs),
                    vad_handler_kwargs=deepcopy(args.vad_handler_kwargs),
                    stt_backend=args.stt_backend.copy_for_pipeline(),
                    llm_backend=args.llm_backend.copy_for_pipeline(),
                    tts_backend=args.tts_backend.copy_for_pipeline(),
                    resource_ledger=result._resources,
                )
                result.pools[name].append(unit)
                result._handlers.extend(unit.handlers)
                index += 1
    except BaseException as exc:
        result._failure = f"Configured pipeline {name} construction failed."
        result.stop()
        raise ConfiguredRuntimeError(result._failure) from exc
    return result


def build_configured_server(
    config: ResolvedConfig,
    stop_event: Event,
    *,
    local: bool = False,
    console_attachment: ConsoleAttachment | None = None,
    agent_options: AgentOptions | None = None,
) -> ConfiguredRuntime:
    """Publish one definition through a server, with an optional loopback client."""
    _validate_counts(config)
    if len(config.pipelines) != 1:
        raise ConfigurationError("Serving requires exactly one selected pipeline definition.")
    client_config = build_configured_client(config, local=True) if local else None
    arguments = _adapt(config)
    worker_enabled = bool(config.runtime.get("livekit_worker", {}).get("enabled", False))
    if worker_enabled:
        # Fail before any model loads: the worker needs the LiveKit connection env and,
        # in local ASR mode, a pipeline STT backend. WorkerIntegrationError must surface
        # untouched (not swallowed into ConfiguredRuntimeError), so this sits outside the
        # server-construction try below.
        from speech_to_speech.s2s_pipeline import validate_local_asr_mode
        from speech_to_speech.worker_integration import SwitchOptions, validate_worker_options

        _worker_args = next(iter(arguments.values()))
        validate_worker_options(SwitchOptions(autostart=True))
        validate_local_asr_mode(stt_backend_name=_worker_args.stt_backend.name)
    result = _build_runtime(arguments, stop_event)
    try:
        from speech_to_speech.api.openai_realtime.audio_client import RealtimeAudioClient
        from speech_to_speech.api.openai_realtime.server import RealtimeServer
        from speech_to_speech.pipeline.spec.introspection import build_graph
        from speech_to_speech.s2s_pipeline import build_llm_proxy_config

        args = next(iter(arguments.values()))
        event = result._events[0]
        pool = next(iter(result.pools.values()))
        # Streaming KV probe sidecar (W3/W5): same default-off installer as the
        # flag-mode build_pipeline path; the shared event is set on runtime stop.
        try:
            from speech_to_speech.pipeline.kv_probe_manager import install_kv_probe_manager

            install_kv_probe_manager(getattr(args, "kv_probe_kwargs", None), stop_event=event)
        except Exception:  # noqa: BLE001 - observability must not break server startup
            logger.exception("Streaming KV probe manager installation failed; continuing without it")
        # 内置情感端点需要一个 SenseVoice handler：STT 不是 SenseVoice（qwen3-asr /
        # whisper / …）时池里没有，内嵌运行时在独立线程里加载一个（崩溃隔离：加载失败
        # 只让情感端点不可用，转写链路不受影响）。池里已有 SenseVoice 时它自己不上。
        from speech_to_speech.embedded_ser import start_embedded_ser

        start_embedded_ser(pool)
        # The embedded agent shares the pipeline event: ConfiguredRuntime.stop()
        # sets it, so the agent never keeps the shutdown waiting.
        agent = None
        if agent_options is not None and agent_options.autostart:
            from speech_to_speech.agent_integration import (
                build_embedded_agent,
                pool_usage_provider,
            )
            from speech_to_speech.api.openai_realtime.reload_assembly import build_reload_provider

            reload_provider, _coordinator = build_reload_provider(pool, lifecycle=result)
            agent = build_embedded_agent(
                agent_options,
                stop_event=event,
                usage_provider=pool_usage_provider(pool),
                reload_provider=reload_provider,
            )
        result.server = RealtimeServer(
            stop_event=event,
            pool=pool,
            host="127.0.0.1" if local else args.realtime_server_kwargs.host,
            port=args.realtime_server_kwargs.port,
            llm_proxy_config=build_llm_proxy_config(
                args.module_kwargs, args.llm_backend, getattr(args, "kv_probe_kwargs", None)
            )
            if args.module_kwargs.enable_llm_proxy
            else None,
            console_attachment=console_attachment,
            agent=agent,
            runtime_graph_provider=lambda: build_graph(config.data, pool),
        )
        result._resources.append(result.server)
        result._handlers.append(result.server)
        if agent is not None:
            result._handlers.append(agent)
        if worker_enabled:
            # Mirror the flag-mode build_pipeline worker block: an embedded runtime that
            # joins LiveKit rooms and transcribes remote audio. Shares the pipeline stop
            # event (like the agent) and runs as a handler thread; it is intentionally NOT
            # added to _resources, so shutdown is driven by the event rather than cleanup.
            from speech_to_speech.livekit_worker import LiveKitWorkerRuntime
            from speech_to_speech.livekit_worker.asr_provider import SttHandlerAdapter
            from speech_to_speech.STT.base_stt_handler import BaseSTTHandler

            livekit = LiveKitWorkerRuntime(event)
            sample_rate = args.vad_handler_kwargs.sample_rate
            for unit in pool:
                # Role lookup + type guard, mirroring the flag-mode build_pipeline worker block.
                handler = unit.by_role("stt")
                if isinstance(handler, BaseSTTHandler):
                    livekit.attach_stt_handler(SttHandlerAdapter(handler, sample_rate))
            result._handlers.append(livekit)
        if client_config is not None:
            result.client = RealtimeAudioClient(event, client_config)
            result._resources.append(result.client)
            result._handlers.append(result.client)
    except BaseException as exc:
        result._failure = "Configured server construction failed."
        result.stop()
        raise ConfiguredRuntimeError(result._failure) from exc
    return result


def run_configured_command(
    command: Literal["serve", "local", "talk"],
    config: ResolvedConfig,
    *,
    console_options: ConsoleOptions | None = None,
    agent_options: AgentOptions | None = None,
) -> None:
    """Own CLI signal handlers and always stop constructed resources."""
    from speech_to_speech.pipeline.console import conversation_output

    settings = config.client or {}
    conversation_only = command in {"local", "talk"} and not (
        settings.get("verbose", False) or settings.get("print_json", False)
    )
    with conversation_output(conversation_only):
        _run_configured_command(
            command,
            config,
            console_options=console_options,
            agent_options=agent_options,
        )


def _run_configured_command(
    command: Literal["serve", "local", "talk"],
    config: ResolvedConfig,
    *,
    console_options: ConsoleOptions | None = None,
    agent_options: AgentOptions | None = None,
) -> None:
    from speech_to_speech.pipeline.transcript_logging import set_log_transcripts, warn_if_log_transcripts_enabled

    stop_event = Event()
    result: ConfiguredRuntime | None = None
    previous = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)}
    try:
        for sig in previous:
            signal.signal(sig, lambda *_: stop_event.set())
        if command == "talk":
            from speech_to_speech.api.openai_realtime.audio_client import listen_and_play_realtime

            client = build_configured_client(config)
            logging.basicConfig(level=config.runtime.get("log_level", "info").upper())
            set_log_transcripts(client.log_transcripts)
            warn_if_log_transcripts_enabled()
            asyncio.run(listen_and_play_realtime(client, stop_event=stop_event))
        else:
            from speech_to_speech.pipeline.console import console, model_startup_output
            from speech_to_speech.s2s_pipeline import setup_logger

            setup_logger(config.runtime.get("log_level", "info"))
            console_attachment = attachment_for_runtime(console_options, config.runtime)
            with model_startup_output(command == "local" and console.quiet):
                result = build_configured_server(
                    config,
                    stop_event,
                    local=command == "local",
                    console_attachment=console_attachment,
                    agent_options=agent_options,
                )
            set_log_transcripts(
                result.client.config.log_transcripts
                if command == "local"
                else config.runtime.get("log_transcripts", False)
            )
            warn_if_log_transcripts_enabled()
            result.start()
            # stop() clears the server, so keep the reference to inspect it after the wait.
            server = result.server
            try:
                result.wait()
            except ConfiguredRuntimeError:
                # The server thread flags the failed bind and then dies, which surfaces
                # here as a worker failure; name the port rather than the worker.
                if getattr(server, "startup_failed", False):
                    raise StartupError(
                        "the Realtime server could not bind its port; console integration aborted."
                    ) from None
                raise
            if getattr(server, "startup_failed", False):
                raise StartupError("the Realtime server could not bind its port; console integration aborted.")
    finally:
        stop_event.set()
        try:
            if result is not None:
                result.stop()
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)
