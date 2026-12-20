import argparse
import inspect
import json
import logging
import os
import signal
import sys
from copy import deepcopy
from dataclasses import dataclass, fields, replace
from pathlib import Path
from queue import Queue
from sys import modules, platform
from threading import Event
from types import FrameType
from typing import Any, Literal, Optional, Sequence

import nltk
import torch
from transformers import HfArgumentParser

from speech_to_speech.agent_integration import AgentOptions
from speech_to_speech.api.openai_realtime.pipeline_unit import NotifyingQueue, OutputSignal, PipelineUnit
from speech_to_speech.arguments_classes.language_model_arguments import MLX_DEFAULT_LM_MODEL
from speech_to_speech.arguments_classes.local_audio_arguments import LocalAudioArguments
from speech_to_speech.arguments_classes.module_arguments import ModuleArguments
from speech_to_speech.arguments_classes.realtime_server_arguments import (
    LocalRealtimeServerArguments,
    RealtimeServerArguments,
)
from speech_to_speech.arguments_classes.streaming_kv_probe_arguments import (
    StreamingKVProbeArguments,
)
from speech_to_speech.arguments_classes.vad_arguments import VADHandlerArguments
from speech_to_speech.backend_registry import (
    LLM_BACKENDS,
    STT_BACKENDS,
    TTS_BACKENDS,
    BackendSelection,
    BackendSpec,
    HandlerContext,
    create_backend_handler,
)
from speech_to_speech.console_integration import (
    ConsoleAttachment,
    ConsoleOptions,
    StartupError,
    attachment_for_server,
)
from speech_to_speech.pipeline.cancel_scope import CancelScope
from speech_to_speech.pipeline.console import console, model_startup_output
from speech_to_speech.pipeline.ports import PortRegistry
from speech_to_speech.pipeline.queue_types import (
    AudioInItem,
    AudioOutItem,
    LMOutItem,
    STTOutItem,
    TextEventItem,
    TextPromptItem,
    TTSInItem,
    VADOutItem,
)
from speech_to_speech.pipeline.speculative_turns import SpeculativeTurnTracker
from speech_to_speech.pipeline.transcript_logging import (
    set_log_transcripts,
    warn_if_log_transcripts_enabled,
)
from speech_to_speech.pipeline.turn_latency import TurnLatencyStore
from speech_to_speech.speech_languages import SpeechLanguageCapabilities, backend_language_capabilities
from speech_to_speech.STT.transcription_notifier import TranscriptionNotifier
from speech_to_speech.utils.thread_manager import ThreadManager
from speech_to_speech.utils.utils import resolve_device
from speech_to_speech.VAD.vad_handler import VADHandler
from speech_to_speech.worker_integration import SwitchOptions, WorkerIntegrationError

# Prefer locally-bundled NLTK data so it never has to fetch punkt/tagger over a
# proxied/air-gapped egress that trips the SSRF guard (CWE-918). On Windows the
# data lives in the repo's cache/nltk_data; in the container it is mounted at
# /root/nltk_data. NLTK_DATA, if set, takes precedence. Missing dirs are skipped.
for _nltk_dir in (
    os.environ.get("NLTK_DATA"),
    str(Path(__file__).resolve().parents[2] / "cache" / "nltk_data"),
    "/root/nltk_data",
):
    if _nltk_dir and os.path.isdir(_nltk_dir) and _nltk_dir not in nltk.data.path:
        nltk.data.path.insert(0, _nltk_dir)

# Ensure that the necessary NLTK resources are available. The paths mirror
# nltk.download's own layout: tokenizers live under tokenizers/, the tagger under
# taggers/. A wrong path never matches the bundled copy, so every start would
# re-download through the proxy and stall behind the egress guard.
for _pkg, _path in (
    ("punkt", "tokenizers/punkt"),
    ("punkt_tab", "tokenizers/punkt_tab"),
    ("averaged_perceptron_tagger_eng", "taggers/averaged_perceptron_tagger_eng"),
):
    try:
        nltk.data.find(_path)
    except Exception:
        try:
            nltk.download(_pkg)
        except Exception:
            # Non-fatal: offline / blocked egress (e.g. container SSRF guard).
            # sent_tokenize falls back to a regex splitter when 'punkt' is
            # missing, so the pipeline still runs.
            pass

# caching allows ~50% compilation time reduction
# see https://docs.google.com/document/d/1y5CRfMLdwEoF1nTk9q8qEu1mgMUuUtvhklPKJ2emLU8/edit#heading=h.o2asbxsrp1ma
CURRENT_DIR = Path(__file__).resolve().parent
os.environ["TORCHINDUCTOR_CACHE_DIR"] = os.path.join(CURRENT_DIR, "tmp")

logger = logging.getLogger(__name__)
logging.getLogger("numba").setLevel(logging.WARNING)  # quiet down numba logs

OPENAI_TTS_PLAYBACK_BUFFER_MS = 196.0


def _mac_preset_defaults(llm_backend: str) -> dict[str, Any]:
    """Return macOS parser defaults, leaving explicit arguments free to override them."""

    defaults: dict[str, Any] = {
        "stt": "parakeet-tdt",
        "llm_backend": "mlx-lm",
        "tts": "qwen3",
        "stt_device": "mps",
        "diarization_device": "mps",
        "paraformer_stt_device": "mps",
        "facebook_mms_device": "mps",
        "qwen3_tts_device": "mps",
    }
    if llm_backend not in {"responses-api", "chat-completions"}:
        defaults["llm_device"] = "mps"
        if llm_backend == "mlx-lm":
            defaults["model_name"] = MLX_DEFAULT_LM_MODEL
    return defaults


@dataclass
class ParsedArguments:
    module_kwargs: ModuleArguments
    realtime_server_kwargs: RealtimeServerArguments
    local_audio_kwargs: LocalAudioArguments
    vad_handler_kwargs: VADHandlerArguments
    stt_backend: BackendSelection
    llm_backend: BackendSelection
    tts_backend: BackendSelection
    # W3 streaming-KV probe options (default-off dataclass; None when a caller
    # constructed ParsedArguments directly, e.g. configured-runtime adapters).
    kv_probe_kwargs: StreamingKVProbeArguments | None = None


def build_llm_proxy_config(
    module_kwargs: ModuleArguments,
    llm_backend: BackendSelection,
    kv_probe_kwargs: StreamingKVProbeArguments | None = None,
) -> Any:
    """Build proxy settings from the selected LLM's normalized configuration."""
    from speech_to_speech.api.openai_realtime.llm_proxy import LLMProxyConfig

    if not llm_backend.spec.capabilities.supports_llm_proxy:
        supported = ", ".join(name for name, spec in LLM_BACKENDS.items() if spec.capabilities.supports_llm_proxy)
        raise ValueError(
            f"The LLM proxy requires a backend with proxy support; choose one of: {supported}. "
            f"Got {llm_backend.name!r}."
        )
    config = llm_backend.config
    allowed_hosts_raw = getattr(kv_probe_kwargs, "kv_lcp_allowed_hosts", "") or ""
    return LLMProxyConfig(
        enabled=module_kwargs.enable_llm_proxy,
        llm_backend=module_kwargs.llm_backend,
        upstream_base_url=config["base_url"],
        upstream_api_key=config["api_key"],
        model_name=config["model_name"],
        connect_timeout_s=module_kwargs.llm_proxy_connect_timeout_s,
        # Route-B suffix experiment stays default-off and host-gated (W5).
        kv_lcp_suffix_only=bool(getattr(kv_probe_kwargs, "kv_lcp_suffix_only", False)),
        kv_lcp_allowed_hosts=[host.strip() for host in allowed_hosts_raw.split(",") if host.strip()],
    )


# Console catalog/UI metadata keys carried by repository argument dataclasses.
# Stock ``HfArgumentParser`` copies ``field.metadata`` verbatim into argparse
# kwargs (only ``aliases`` is popped), and modern argparse rejects unknown
# Action kwargs with ``TypeError: ... got an unexpected keyword argument
# 'hot_reloadable'``. Filter to kwargs the installed argparse actually accepts
# at the parser boundary only: the dataclass metadata itself stays intact for
# console catalog/UI introspection and YAML validation.
_ARGPARSE_ACTION_PARAMS = frozenset(
    name
    for name, parameter in inspect.signature(argparse.Action.__init__).parameters.items()
    if name != "self" and parameter.kind is not inspect.Parameter.VAR_KEYWORD
) | {"action"}  # ``action`` is consumed by ``ArgumentParser.add_argument`` itself.


class MetadataSafeHfArgumentParser(HfArgumentParser):
    """HfArgumentParser that ignores non-argparse dataclass metadata keys."""

    def add_argument(self, *args: Any, **kwargs: Any) -> argparse.Action:  # type: ignore[override]
        for key in tuple(kwargs):
            if key not in _ARGPARSE_ACTION_PARAMS:
                kwargs.pop(key)
        return super().add_argument(*args, **kwargs)


def _parse_selected_cli_configs(
    parser: HfArgumentParser,
    pipeline_args: list[str],
    selected_specs: Sequence[BackendSpec],
) -> tuple[Any, ...]:
    """Parse selected configs while accepting legacy options for inactive backends."""

    *parsed, remaining = parser.parse_args_into_dataclasses(
        args=pipeline_args,
        return_remaining_strings=True,
    )
    if not remaining:
        return tuple(parsed)

    selected_types = {spec.config_type for spec in selected_specs}
    inactive_types: list[type[Any]] = []
    for registry in (STT_BACKENDS, LLM_BACKENDS, TTS_BACKENDS):
        for spec in registry.values():
            if spec.config_type not in selected_types and spec.config_type not in inactive_types:
                inactive_types.append(spec.config_type)

    compatibility_parser = MetadataSafeHfArgumentParser(
        tuple(inactive_types),  # type: ignore[arg-type]
        add_help=False,
        allow_abbrev=False,
        conflict_handler="resolve",
    )
    known_options = compatibility_parser._option_string_actions
    _, unknown = compatibility_parser.parse_known_args(remaining)
    if unknown:
        raise ValueError(f"Some specified arguments are not used by the HfArgumentParser: {unknown}")

    ignored_options = sorted({token.split("=", 1)[0] for token in remaining if token.split("=", 1)[0] in known_options})
    logger.warning(
        "Ignoring options for inactive backends: %s",
        ", ".join(ignored_options),
    )
    return tuple(parsed)


def parse_arguments(
    argv: Sequence[str] | None = None,
    *,
    command: Literal["serve", "local"] = "serve",
) -> ParsedArguments:
    module_defaults = ModuleArguments()
    assert module_defaults.stt is not None
    assert module_defaults.llm_backend is not None
    assert module_defaults.tts is not None

    pipeline_args = list(sys.argv[1:] if argv is None else argv)
    _is_json = len(pipeline_args) == 1 and pipeline_args[0].endswith(".json")
    pipeline_json: dict[str, Any] | None = None
    if _is_json:
        with open(pipeline_args[0]) as _f:
            pipeline_json = json.load(_f)
        _mac_preset_enabled = bool(pipeline_json.get("mac_optimal_settings", False))
        _llm_name = pipeline_json.get("llm_backend") or (
            "mlx-lm" if _mac_preset_enabled else module_defaults.llm_backend
        )
        if _mac_preset_enabled:
            pipeline_json = {**_mac_preset_defaults(_llm_name), **pipeline_json}
        _stt_name = pipeline_json.get("stt") or module_defaults.stt
        _tts_name = pipeline_json.get("tts") or module_defaults.tts
    else:
        _pre = argparse.ArgumentParser(prog=f"speech-to-speech {command}", add_help=False)
        _pre.add_argument("--mac-optimal-settings", action="store_true")
        _pre.add_argument("--stt", choices=tuple(STT_BACKENDS))
        _pre.add_argument("--llm_backend", "--llm-backend", choices=tuple(LLM_BACKENDS))
        _pre.add_argument("--tts", choices=tuple(TTS_BACKENDS))
        _pre_args = _pre.parse_known_args(pipeline_args)[0]
        _mac_preset_enabled = _pre_args.mac_optimal_settings
        _stt_name = _pre_args.stt or module_defaults.stt
        _llm_name = _pre_args.llm_backend or ("mlx-lm" if _mac_preset_enabled else module_defaults.llm_backend)
        _tts_name = _pre_args.tts or module_defaults.tts

    selected_specs = []
    for registry, name in (
        (STT_BACKENDS, _stt_name),
        (LLM_BACKENDS, _llm_name),
        (TTS_BACKENDS, _tts_name),
    ):
        try:
            selected_specs.append(registry[name])
        except KeyError as exc:
            choices = ", ".join(registry)
            raise ValueError(f"Unsupported backend {name!r}; choose one of: {choices}.") from exc

    logger.debug(
        "Backend pre-parse: stt=%s, llm=%s, tts=%s",
        _stt_name,
        _llm_name,
        _tts_name,
    )

    server_arguments_class = RealtimeServerArguments if command == "serve" else LocalRealtimeServerArguments
    argument_classes: list[type[Any]] = [
        ModuleArguments,
        StreamingKVProbeArguments,
        server_arguments_class,
    ]
    if command == "local":
        argument_classes.append(LocalAudioArguments)
    argument_classes.extend(
        [
            VADHandlerArguments,
            *(spec.config_type for spec in selected_specs),
        ]
    )
    parser = MetadataSafeHfArgumentParser(tuple(argument_classes), prog=f"speech-to-speech {command}")  # type: ignore[arg-type]
    mac_action = parser._option_string_actions.pop("--mac_optimal_settings")
    mac_action.option_strings = [option for option in mac_action.option_strings if option != "--mac_optimal_settings"]
    if _mac_preset_enabled:
        parser.set_defaults(**_mac_preset_defaults(_llm_name))

    if _is_json:
        assert pipeline_json is not None
        parsed = parser.parse_dict(pipeline_json, allow_extra_keys=True)
    else:
        parsed = _parse_selected_cli_configs(parser, pipeline_args, selected_specs)

    # Build a {type: instance} lookup so field assignment is order-independent.
    by_type: dict[type, Any] = {type(obj): obj for obj in parsed}
    logger.debug("Parsed %d argument classes: %s", len(by_type), [t.__name__ for t in by_type])
    if command == "serve":
        realtime_server_kwargs = by_type[RealtimeServerArguments]
    else:
        realtime_server_kwargs = RealtimeServerArguments(
            host="127.0.0.1",
            port=by_type[LocalRealtimeServerArguments].port,
        )

    module_kwargs = by_type[ModuleArguments]
    if module_kwargs.diarization and module_kwargs.diarization_model_name is None:
        module_kwargs.diarization_model_name = "nvidia/Nemotron-3-Diarization"
    module_kwargs.stt = _stt_name
    module_kwargs.llm_backend = _llm_name
    module_kwargs.tts = _tts_name
    args = ParsedArguments(
        module_kwargs=module_kwargs,
        realtime_server_kwargs=realtime_server_kwargs,
        local_audio_kwargs=by_type.get(LocalAudioArguments, LocalAudioArguments()),
        vad_handler_kwargs=by_type[VADHandlerArguments],
        stt_backend=BackendSelection(
            selected_specs[0], selected_specs[0].normalize(by_type[selected_specs[0].config_type])
        ),
        llm_backend=BackendSelection(
            selected_specs[1], selected_specs[1].normalize(by_type[selected_specs[1].config_type])
        ),
        tts_backend=BackendSelection(
            selected_specs[2], selected_specs[2].normalize(by_type[selected_specs[2].config_type])
        ),
        kv_probe_kwargs=by_type.get(StreamingKVProbeArguments),
    )
    return args


def setup_logger(log_level: str) -> None:
    global logger
    from speech_to_speech.pipeline.log_context import PipelineLogFilter

    logging.basicConfig(
        level=log_level.upper(),
        format="%(asctime)s - %(pipeline_prefix)s%(name)s - %(levelname)s - %(message)s",
    )
    # Attach the filter to every existing handler so each LogRecord gets a
    # `pipeline_prefix` attribute (matching the format string above).
    pipeline_filter = PipelineLogFilter()
    for h in logging.getLogger().handlers:
        h.addFilter(pipeline_filter)

    logger = logging.getLogger(__name__)

    # torch compile logs
    if log_level == "debug":
        torch._logging.set_logs(graph_breaks=True, recompiles=True, cudagraphs=True)


def check_mac_settings(module_kwargs: ModuleArguments) -> None:
    if platform == "darwin":
        if module_kwargs.device == "cuda":
            raise ValueError("Cannot use CUDA on macOS. Please set the device to 'cpu' or 'mps'.")
        if module_kwargs.llm_backend != "mlx-lm":
            logger.warning(
                "For macOS users, it is recommended to use mlx-lm. You can activate it by passing --llm_backend mlx-lm."
            )
        if module_kwargs.tts not in ("pocket", "phonon", "kokoro", "omnivoice", "irodori", "qwen3"):
            logger.warning(
                "For macOS users, it is recommended to use qwen3 for TTS "
                "(pocket, phonon, kokoro, omnivoice, and irodori are also valid options)."
            )


def validate_torch_num_threads(value: Any) -> None:
    if value is not None and (type(value) is not int or value < 1):
        raise ValueError(f"--torch_num_threads must be a positive integer; got {value!r}.")


def apply_torch_num_threads(module_kwargs: ModuleArguments) -> None:
    """Apply an explicit --torch_num_threads; with it unset, leave PyTorch's thread count alone."""
    if module_kwargs.torch_num_threads is not None:
        torch.set_num_threads(module_kwargs.torch_num_threads)


def prepare_module_args(module_kwargs: ModuleArguments, llm_backend: BackendSelection) -> None:
    validate_torch_num_threads(module_kwargs.torch_num_threads)
    for kind in ("stt", "tts"):
        declared = getattr(module_kwargs, f"{kind}_supported_languages")
        if declared is not None:
            normalized = SpeechLanguageCapabilities(languages=frozenset(declared)).languages
            setattr(module_kwargs, f"{kind}_supported_languages", sorted(normalized or ()))
    if module_kwargs.diarization_model_name and module_kwargs.stt == "none":
        raise ValueError("Speaker-aware conversation requires an STT backend; --stt none does not produce transcripts.")
    if module_kwargs.diarization_model_name and not 0 < module_kwargs.diarization_threshold < 1:
        raise ValueError("--diarization_threshold must be between 0 and 1.")
    if module_kwargs.tts is None:
        module_kwargs.tts = "qwen3"
    if module_kwargs.stt == "none" and not llm_backend.spec.capabilities.supports_audio_input:
        supported = ", ".join(name for name, spec in LLM_BACKENDS.items() if spec.capabilities.supports_audio_input)
        raise ValueError(f"--stt none requires an audio-input LLM backend; choose one of: {supported}.")
    if module_kwargs.enable_llm_proxy and not llm_backend.spec.capabilities.supports_llm_proxy:
        supported = ", ".join(name for name, spec in LLM_BACKENDS.items() if spec.capabilities.supports_llm_proxy)
        raise ValueError(
            f"The LLM proxy requires a backend with proxy support; choose one of: {supported}. "
            f"Got {llm_backend.name!r}."
        )
    if platform == "darwin":
        check_mac_settings(module_kwargs)


def prepare_all_args(args: ParsedArguments) -> None:
    """Validate selectors and apply the global device to selected configs only."""

    prepare_module_args(args.module_kwargs, args.llm_backend)
    if args.module_kwargs.device is None:
        return
    for field_name in ("stt_backend", "llm_backend", "tts_backend"):
        selection = getattr(args, field_name)
        if "device" not in selection.config:
            continue
        config = {**selection.config, "device": args.module_kwargs.device}
        setattr(args, field_name, replace(selection, config=config))


def apply_diarization_switch(module_kwargs: Any, enabled: bool) -> None:
    """--with-diarization ⇔ 现有流式分离参数（spec 决策 2：不移植 sherpa-onnx）。

    开启时沿用 parse_arguments 的默认模型补齐规则：流式分离 handler 以
    ``module_kwargs.diarization_model_name`` 为门，缺省则开关不生效。
    """
    module_kwargs.diarization = bool(enabled)
    if enabled and getattr(module_kwargs, "diarization_model_name", None) is None:
        module_kwargs.diarization_model_name = "nvidia/Nemotron-3-Diarization"


def validate_local_asr_mode(*, stt_backend_name: str | None) -> None:
    """local ASR 模式要求 serve 已选 STT 定义（spec §9）。"""
    if os.environ.get("LIVEKIT_WORKER_ASR_MODE", "gateway").strip().lower() != "local":
        return
    if not stt_backend_name or stt_backend_name == "none":
        raise WorkerIntegrationError(
            "LIVEKIT_WORKER_ASR_MODE=local requires a --stt backend definition; "
            "select one or switch the worker ASR to gateway."
        )


def _build_handlers(
    *,
    stop_event: Event,
    should_listen: Event,
    recv_audio_chunks_queue: Queue[AudioInItem],
    spoken_prompt_queue: Queue[VADOutItem],
    stt_output_queue: Queue[STTOutItem],
    text_prompt_queue: Queue[TextPromptItem],
    lm_response_queue: Queue[LMOutItem],
    lm_processed_queue: Queue[TTSInItem],
    send_audio_chunks_queue: Queue[AudioOutItem],
    text_output_queue: Queue[TextEventItem],
    module_kwargs: ModuleArguments,
    vad_handler_kwargs: VADHandlerArguments,
    stt_backend: BackendSelection,
    llm_backend: BackendSelection,
    tts_backend: BackendSelection,
    speculative_turns: SpeculativeTurnTracker,
    cancel_scope: CancelScope,
    pipeline_index: int,
    response_playing: Event | None = None,
    resource_ledger: list[Any] | None = None,
) -> tuple[list[Any], dict[str, Any]]:
    """Build a handler chain: VAD → STT/AudioInput → LM → TTS.

    Returns ``(handlers, roles)``: the ordered chain for ThreadManager, plus
    the role -> handler registry consumed by PortRegistry (design §7.1).
    """
    from speech_to_speech.LLM.lm_output_processor import LMOutputProcessor

    roles: dict[str, Any] = {}
    vad = VADHandler(
        stop_event,
        queue_in=recv_audio_chunks_queue,
        queue_out=spoken_prompt_queue,
        setup_args=(should_listen,),
        setup_kwargs={
            **{
                config_field.name: deepcopy(getattr(vad_handler_kwargs, config_field.name))
                for config_field in fields(vad_handler_kwargs)
            },
            "text_output_queue": text_output_queue,
            "speculative_turns": speculative_turns,
            "response_playing": response_playing,
        },
    )
    roles["vad"] = vad

    if resource_ledger is not None:
        resource_ledger.append(vad)
    # Loading Silero sets PyTorch to one thread for the whole process. Re-apply an explicit
    # --torch_num_threads after every VAD build, before the other models load and warm up.
    apply_torch_num_threads(module_kwargs)

    side_handlers: list[Any] = []
    if module_kwargs.diarization_model_name:
        from speech_to_speech.diarization import StreamingDiarizer
        from speech_to_speech.diarization.streaming import DIARIZATION_DEVICES
        from speech_to_speech.diarization.worker import DiarizationWorker

        diarization_device = resolve_device(
            module_kwargs.device or module_kwargs.diarization_device,
            DIARIZATION_DEVICES,
            "Nemotron diarization",
        )
        if diarization_device == "cpu":
            logger.warning(
                "Diarization is using CPU; sustained speech can outpace inference and disable speaker labels "
                "until reconnect. CUDA, NPU, or MPS is recommended for live sessions."
            )
        diarizer = StreamingDiarizer.from_pretrained(
            module_kwargs.diarization_model_name,
            revision=module_kwargs.diarization_revision,
            device=diarization_device,
            dtype=module_kwargs.diarization_dtype,
            streaming_mode=module_kwargs.diarization_streaming_mode,
            threshold=module_kwargs.diarization_threshold,
        )
        if resource_ledger is not None:
            resource_ledger.append(diarizer)
        if diarizer.sample_rate != vad_handler_kwargs.sample_rate:
            raise ValueError("Diarization and VAD must use the same audio sample rate.")
        diarizer.warmup()
        logger.info(
            "Diarization ready: device=%s mode=%s; speaker labels will accompany completed transcriptions",
            diarization_device,
            module_kwargs.diarization_streaming_mode,
        )
        vad.diarization_worker = DiarizationWorker(diarizer, stop_event)
        if resource_ledger is not None:
            # The worker takes ownership after all model preparation succeeds.
            resource_ledger.remove(diarizer)
            resource_ledger.append(vad.diarization_worker)
        side_handlers.append(vad.diarization_worker)
        roles["diarization"] = vad.diarization_worker

    needs_notifier = not stt_backend.spec.capabilities.bypasses_transcription_notifier
    stt_queue_out: Queue[Any] = stt_output_queue if needs_notifier else text_prompt_queue
    stt_context = HandlerContext(
        stop_event=stop_event,
        queue_in=spoken_prompt_queue,
        queue_out=stt_queue_out,
        text_output_queue=text_output_queue,
        should_listen=should_listen,
        cancel_scope=cancel_scope,
        speculative_turns=speculative_turns,
        pipeline_index=pipeline_index,
        sample_rate=vad_handler_kwargs.sample_rate,
        enable_live_transcription=module_kwargs.enable_live_transcription,
        live_transcription_update_interval=module_kwargs.live_transcription_update_interval,
    )
    stt_handler = create_backend_handler(stt_backend, stt_context)
    roles["stt"] = stt_handler
    if resource_ledger is not None:
        resource_ledger.append(stt_handler)
    if stt_backend.spec.capabilities.streams_audio_chunks:
        vad.streaming_stt_sink = stt_handler
    if stt_backend.name == "openai" and stt_backend.config.get("max_window_s") is not None:
        vad.transcription_window_samples = int(stt_backend.config["max_window_s"] * vad.sample_rate)
        stt_handler.window_partials_enabled = module_kwargs.enable_live_transcription
    speech_input_handlers = [stt_handler]
    if needs_notifier:
        transcription_notifier = TranscriptionNotifier(
            stop_event,
            queue_in=stt_output_queue,
            queue_out=text_prompt_queue,  # type: ignore[arg-type]
            setup_kwargs={
                "text_output_queue": text_output_queue,
                "should_listen": should_listen,
            },
        )
        if resource_ledger is not None:
            resource_ledger.append(transcription_notifier)
        speech_input_handlers.append(transcription_notifier)
        roles["transcription_notifier"] = transcription_notifier

    def handler_context(queue_in: Queue[Any], queue_out: Queue[Any]) -> HandlerContext:
        return HandlerContext(
            stop_event=stop_event,
            queue_in=queue_in,
            queue_out=queue_out,
            text_output_queue=text_output_queue,
            should_listen=should_listen,
            cancel_scope=cancel_scope,
            speculative_turns=speculative_turns,
            pipeline_index=pipeline_index,
            sample_rate=vad_handler_kwargs.sample_rate,
            enable_live_transcription=module_kwargs.enable_live_transcription,
            live_transcription_update_interval=module_kwargs.live_transcription_update_interval,
            detect_llm_output_language=module_kwargs.detect_llm_output_language,
        )

    lm_context = handler_context(text_prompt_queue, lm_response_queue)
    lm = create_backend_handler(
        llm_backend,
        lm_context,
    )
    roles["llm"] = lm

    if resource_ledger is not None:
        resource_ledger.append(lm)

    lm_processor = LMOutputProcessor(
        stop_event,
        queue_in=lm_response_queue,
        queue_out=lm_processed_queue,
        setup_kwargs={
            "speculative_turns": speculative_turns,
            "text_output_queue": text_output_queue,
            "detect_llm_output_language": module_kwargs.detect_llm_output_language,
            "cancel_scope": cancel_scope,
        },
    )
    roles["lm_processor"] = lm_processor

    if resource_ledger is not None:
        resource_ledger.append(lm_processor)

    tts_output_queue: Queue[AudioOutItem] = Queue() if module_kwargs.enable_visemes else send_audio_chunks_queue
    tts_context = handler_context(lm_processed_queue, tts_output_queue)
    tts = create_backend_handler(
        tts_backend,
        tts_context,
    )
    roles["tts"] = tts

    if resource_ledger is not None:
        resource_ledger.append(tts)

    handlers = [vad, *side_handlers, *speech_input_handlers, lm, lm_processor, tts]
    if module_kwargs.enable_visemes:
        from speech_to_speech.STV.w2v_stv_handler import Wav2Vec2STVHandler

        handlers.append(
            Wav2Vec2STVHandler(
                stop_event,
                queue_in=tts_output_queue,
                queue_out=send_audio_chunks_queue,
                setup_kwargs={
                    "model_name": module_kwargs.stv_model_name,
                    "device": module_kwargs.device or module_kwargs.stv_device,
                    "cancel_scope": cancel_scope,
                },
            )
        )
        if resource_ledger is not None:
            resource_ledger.append(handlers[-1])
        roles["visemes"] = handlers[-1]
    return handlers, roles


def _stt_session_languages(selection: BackendSelection, handler: Any) -> set[str] | None:
    if selection.name == "zerogpu":
        return set(handler.language_capabilities.languages)
    if selection.name == "nemotron-streaming" and getattr(handler, "_is_farsi", False):
        return {"fa"}
    if selection.name == "faster-whisper":
        supported = getattr(getattr(handler, "model", None), "supported_languages", None)
        return set(supported) if supported is not None else None
    if selection.name == "whisper":
        generation_config = getattr(getattr(handler, "model", None), "generation_config", None)
        # Transformers rejects any language argument for an English-only checkpoint.
        return set() if getattr(generation_config, "is_multilingual", None) is False else None
    if selection.name == "qwen3-asr":
        return set(modules[type(handler).__module__].SUPPORTED_LANGUAGES)
    if selection.name in {
        "parakeet-tdt",
        "parakeet-unified",
        "paraformer",
        "openai-realtime",
        "vllm-realtime",
    }:
        return set()
    return None


def _build_pipeline_unit(
    *,
    index: int,
    stop_event: Event,
    module_kwargs: ModuleArguments,
    vad_handler_kwargs: VADHandlerArguments,
    stt_backend: BackendSelection,
    llm_backend: BackendSelection,
    tts_backend: BackendSelection,
    resource_ledger: list[Any] | None = None,
) -> "PipelineUnit":
    """Build one isolated pipeline with its own state and queues.

    Returns a PipelineUnit that lives inside RealtimeServer's pool. Handler instances
    are returned in `unit.handlers`; the caller threads them via ThreadManager. No uvicorn
    is created here — the single server is owned by RealtimeServer.
    """
    from speech_to_speech.api.openai_realtime.service import RealtimeService

    # Per-unit copies isolate any setup-time mutation performed by third-party libraries.
    vad_kw = deepcopy(vad_handler_kwargs)
    stt_selection = stt_backend.copy_for_pipeline()
    llm_selection = llm_backend.copy_for_pipeline()
    tts_selection = tts_backend.copy_for_pipeline()

    should_listen = Event()
    response_playing = Event()
    cancel_scope = CancelScope()
    speculative_turns = SpeculativeTurnTracker()
    turn_latency_store = TurnLatencyStore()
    speculative_turns.wait_observer = turn_latency_store.record_smart_wait
    output_signal = OutputSignal()
    recv_audio_chunks_queue: Queue[AudioInItem] = Queue()
    send_audio_chunks_queue: Queue[AudioOutItem] = NotifyingQueue(signal=output_signal)
    spoken_prompt_queue: Queue[VADOutItem] = Queue()
    stt_output_queue: Queue[STTOutItem] = Queue()
    text_prompt_queue: Queue[TextPromptItem] = Queue()
    lm_response_queue: Queue[LMOutItem] = Queue()
    lm_processed_queue: Queue[TTSInItem] = Queue()
    text_output_queue: Queue[TextEventItem] = NotifyingQueue(signal=output_signal)

    chat_size = llm_selection.config.get("chat_size", 10)
    default_instructions = llm_selection.config.get("init_chat_prompt")

    service = RealtimeService(
        text_prompt_queue=text_prompt_queue,
        should_listen=should_listen,
        chat_size=chat_size,
        speculative_turns=speculative_turns,
        turn_latency_store=turn_latency_store,
        default_instructions=default_instructions,
    )

    if module_kwargs.enable_live_transcription and not stt_selection.spec.capabilities.streams_audio_chunks:
        vad_kw.enable_realtime_transcription = True
        vad_kw.realtime_processing_pause = module_kwargs.live_transcription_update_interval

    handlers, roles = _build_handlers(
        stop_event=stop_event,
        should_listen=should_listen,
        recv_audio_chunks_queue=recv_audio_chunks_queue,
        spoken_prompt_queue=spoken_prompt_queue,
        stt_output_queue=stt_output_queue,
        text_prompt_queue=text_prompt_queue,
        lm_response_queue=lm_response_queue,
        lm_processed_queue=lm_processed_queue,
        send_audio_chunks_queue=send_audio_chunks_queue,
        text_output_queue=text_output_queue,
        module_kwargs=module_kwargs,
        vad_handler_kwargs=vad_kw,
        stt_backend=stt_selection,
        llm_backend=llm_selection,
        tts_backend=tts_selection,
        speculative_turns=speculative_turns,
        cancel_scope=cancel_scope,
        pipeline_index=index,
        response_playing=response_playing,
        **({"resource_ledger": resource_ledger} if resource_ledger is not None else {}),
    )
    for h in handlers:
        h.pipeline_index = index
        h.turn_latency_store = turn_latency_store
        h.unit_index = index
    for role, handler in roles.items():
        handler.node_id = role

    # Validate only against language sets already known to the active backends.
    # Roles name the stage handlers directly, so the chain order
    # (STT → [notifier] → LM → processor → TTS → [visemes]) is not decoded from positions.
    try:
        stt_handler = roles["stt"]
        tts_handler = roles["tts"]
    except KeyError as exc:
        raise RuntimeError(f"pipeline assembly produced no handler for role {exc}") from None
    service.stt_supported_languages = _stt_session_languages(stt_selection, stt_handler)
    setup_language = stt_selection.config.get("language")
    service.stt_auto_reset_supported = not (
        stt_selection.name == "openai-realtime" and isinstance(setup_language, str) and bool(setup_language.strip())
    )

    tts_module = modules[type(tts_handler).__module__]
    if tts_selection.name == "zerogpu":
        service.tts_supported_languages = set(tts_handler.supported_languages)
    elif tts_selection.name == "kokoro":
        service.tts_supported_languages = {"en", "ja", "zh", "fr", "es", "it", "pt", "hi"}
    elif tts_selection.name == "facebookMMS":
        service.tts_supported_languages = set(tts_module.WHISPER_LANGUAGE_TO_FACEBOOK_LANGUAGE)
    elif tts_selection.name == "supertonic":
        service.tts_supported_languages = set(tts_module.SUPERTONIC_LANGUAGE_CODES)
    elif tts_selection.name == "qwen3":
        service.tts_supported_languages = {code for code in tts_module.QWEN3_LANGUAGE_ALIASES if len(code) == 2}
    elif tts_selection.name in {"chatTTS", "pocket"}:
        service.tts_supported_languages = set()
    elif tts_selection.name == "phonon":
        # The preview runtime fixes text normalization at model load. Allow
        # the configured language, but reject session changes we cannot honor.
        language = tts_handler.language
        service.tts_supported_languages = {language} if language != "none" else set()

    for selection, handler in ((stt_selection, stt_handler), (tts_selection, tts_handler)):
        kind = selection.kind
        capabilities = backend_language_capabilities(kind, selection.name, selection.config, handler)
        if not isinstance(getattr(handler, "language_capabilities", None), SpeechLanguageCapabilities):
            handler.language_capabilities = capabilities
        declared = getattr(module_kwargs, f"{kind}_supported_languages")
        automatic = getattr(module_kwargs, f"{kind}_auto_language_supported")
        if declared is not None:
            if capabilities.languages is not None and capabilities.languages != frozenset(declared):
                raise ValueError(f"--{kind}_supported_languages conflicts with the active backend's declared coverage.")
            capabilities = replace(capabilities, languages=frozenset(declared))
        if automatic is not None:
            if capabilities.supports_auto is not None and capabilities.supports_auto != automatic:
                raise ValueError(f"--{kind}_auto_language_supported conflicts with the active backend's auto support.")
            capabilities = replace(capabilities, supports_auto=automatic)
        setattr(service, f"{kind}_language_capabilities", capabilities)
        if capabilities.languages is not None:
            allowed = getattr(service, f"{kind}_supported_languages")
            known = set(capabilities.languages)
            setattr(service, f"{kind}_supported_languages", known if allowed is None else allowed & known)

    from speech_to_speech.stage_context import StageContextStore

    stage_context = StageContextStore(
        stt=stt_selection,
        llm=llm_selection,
        tts=tts_selection,
        vad_kwargs=vad_kw,
        module_kwargs=module_kwargs,
    )

    # 命名队列与角色注册（设计 §7.1）：stt_output/tts_output 恒等于对应
    # handler 的真实 queue_out（bypass notifier / visemes 分叉由装配保证）。
    ports = PortRegistry()
    ports.register_queue("recv_audio", recv_audio_chunks_queue)
    ports.register_queue("spoken_prompt", spoken_prompt_queue)
    ports.register_queue("stt_output", stt_handler.queue_out)
    ports.register_queue("text_prompt", text_prompt_queue)
    ports.register_queue("lm_response", lm_response_queue)
    ports.register_queue("lm_processed", lm_processed_queue)
    ports.register_queue("tts_output", tts_handler.queue_out)
    ports.register_queue("send_audio", send_audio_chunks_queue)
    ports.register_queue("text_output", text_output_queue)
    for role, handler in roles.items():
        ports.register_role(role, handler)

    unit = PipelineUnit(
        index=index,
        service=service,
        cancel_scope=cancel_scope,
        stop_event=stop_event,
        speculative_turns=speculative_turns,
        should_listen=should_listen,
        response_playing=response_playing,
        input_queue=recv_audio_chunks_queue,
        output_queue=send_audio_chunks_queue,
        text_output_queue=text_output_queue,
        text_prompt_queue=text_prompt_queue,
        output_signal=output_signal,
        handlers=handlers,
        ports=ports,
        stage_context=stage_context,
    )
    handlers[0].has_pending_playback = unit.has_pending_playback
    return unit


def build_pipeline(
    args: ParsedArguments,
    stop_event: Event,
    *,
    host: str | None = None,
    console_attachment: ConsoleAttachment | None = None,
    agent_options: AgentOptions | None = None,
    livekit_options: SwitchOptions | None = None,
) -> ThreadManager:
    """Build a pool of pipeline units behind one server."""
    from speech_to_speech.api.openai_realtime.server import RealtimeServer

    module_kwargs = args.module_kwargs
    pool = [
        _build_pipeline_unit(
            index=index,
            stop_event=stop_event,
            module_kwargs=module_kwargs,
            vad_handler_kwargs=args.vad_handler_kwargs,
            stt_backend=args.stt_backend,
            llm_backend=args.llm_backend,
            tts_backend=args.tts_backend,
        )
        for index in range(module_kwargs.num_pipelines)
    ]

    # 内嵌情感服务：STT 不是 SenseVoice 时，池里没有情绪来源，单独加载一个
    # SenseVoiceSmall 供内置情感端点使用（崩溃隔离，详见 embedded_ser.py）。
    from speech_to_speech.embedded_ser import start_embedded_ser

    start_embedded_ser(pool)

    # The embedded agent shares the server's stop event: the server's finally
    # block sets it on a failed bind, and ThreadManager.stop() sets it too, so
    # the agent never keeps the process alive.
    # Created before the embedded agent: the reload provider needs the manager to
    # start rebuilt stage threads. The handlers join its list further down.
    managed: list[Any] = []
    manager = ThreadManager(managed)
    agent = None
    if agent_options is not None and agent_options.autostart:
        from speech_to_speech.agent_integration import build_embedded_agent, pool_usage_provider
        from speech_to_speech.api.openai_realtime.handler_lifecycle import ThreadManagerLifecycle
        from speech_to_speech.api.openai_realtime.reload_assembly import build_reload_provider

        reload_provider, _coordinator = build_reload_provider(pool, lifecycle=ThreadManagerLifecycle(manager))
        agent = build_embedded_agent(
            agent_options,
            stop_event=stop_event,
            usage_provider=pool_usage_provider(pool),
            reload_provider=reload_provider,
        )

    # The embedded LiveKit transcript worker shares the same stop event and follows
    # the same ThreadManager handler protocol (run() + stop_event) as the agent.
    livekit_runtime = None
    if livekit_options is not None and livekit_options.autostart:
        from speech_to_speech.livekit_worker import LiveKitWorkerRuntime
        from speech_to_speech.livekit_worker.asr_provider import SttHandlerAdapter
        from speech_to_speech.STT.base_stt_handler import BaseSTTHandler

        livekit_runtime = LiveKitWorkerRuntime(stop_event)
        # local ASR 模式注入 pipeline STT handler（gateway 模式忽略）。按角色取 STT，
        # isinstance 只作类型守卫（"none" 后端的 AudioInputNotifier 占着该角色但不是 STT），
        # 由 SttHandlerAdapter 把 process 契约包装成 worker 的 transcribe_chunk。
        handler_sample_rate = args.vad_handler_kwargs.sample_rate
        for unit in pool:
            handler = unit.by_role("stt")
            if isinstance(handler, BaseSTTHandler):
                livekit_runtime.attach_stt_handler(SttHandlerAdapter(handler, handler_sample_rate))

    # Streaming KV probe sidecar (W3/W5): strictly default-off. When enabled it
    # installs the process KVProbeManager, subscribes the generic pipeline-event
    # listener and arms a stop_event watcher that removes the listener and stops
    # the manager. Observability-only: any failure here must not break startup.
    kv_probe_kwargs = getattr(args, "kv_probe_kwargs", None)
    try:
        from speech_to_speech.pipeline.kv_probe_manager import install_kv_probe_manager

        install_kv_probe_manager(kv_probe_kwargs, stop_event=stop_event)
    except Exception:  # noqa: BLE001
        logger.exception("Streaming KV probe manager installation failed; continuing without it")

    server = RealtimeServer(
        stop_event=stop_event,
        pool=pool,
        host=host or args.realtime_server_kwargs.host,
        port=args.realtime_server_kwargs.port,
        llm_proxy_config=(
            build_llm_proxy_config(module_kwargs, args.llm_backend, kv_probe_kwargs)
            if module_kwargs.enable_llm_proxy
            else None
        ),
        console_attachment=console_attachment,
        agent=agent,
    )

    for unit in pool:
        managed.extend(unit.handlers)
    managed.append(server)
    if agent is not None:
        managed.append(agent)
    if livekit_runtime is not None:
        managed.append(livekit_runtime)
    return manager


def build_local_pipeline(
    args: ParsedArguments,
    stop_event: Event,
    *,
    console_attachment: ConsoleAttachment | None = None,
    livekit_options: SwitchOptions | None = None,
) -> ThreadManager:
    """Compose the canonical server and audio client over a forced loopback URL."""

    from speech_to_speech.api.openai_realtime.audio_client import (
        RealtimeAudioClient,
        RealtimeAudioClientConfig,
        load_realtime_tool_module,
    )

    local_audio = args.local_audio_kwargs
    playback_buffer_ms = local_audio.local_audio_playback_buffer_ms
    if playback_buffer_ms is None:
        playback_buffer_ms = OPENAI_TTS_PLAYBACK_BUFFER_MS if args.tts_backend.name == "openai" else 0.0
    tools: list[dict[str, Any]] = []
    tool_executor = None
    tool_response_create = True
    if local_audio.local_audio_tool_module:
        tools, tool_executor, tool_response_create = load_realtime_tool_module(local_audio.local_audio_tool_module)
    # Validate the client config before loading models.
    client_config = RealtimeAudioClientConfig(
        url=f"ws://127.0.0.1:{args.realtime_server_kwargs.port}/v1/realtime",
        api_key="local",
        chunk_size=local_audio.local_audio_chunk_size,
        playback_buffer_ms=playback_buffer_ms,
        input_device=local_audio.local_audio_input_device,
        output_device=local_audio.local_audio_output_device,
        print_json=local_audio.local_audio_print_json,
        verbose=local_audio.verbose,
        block_mic_during_playback=local_audio.local_audio_block_mic_during_playback,
        vad_threshold=local_audio.local_audio_vad_threshold,
        interrupt_response=local_audio.local_audio_interrupt_response,
        echo_cancellation=local_audio.local_audio_echo_cancellation,
        tools=tools,
        tool_executor=tool_executor,
        tool_response_create=tool_response_create,
    )
    server_manager = build_pipeline(
        args, stop_event, host="127.0.0.1", console_attachment=console_attachment,
        livekit_options=livekit_options,
    )
    if args.tts_backend.name == "phonon":
        from speech_to_speech.TTS.phonon_tts_handler import PhononTTSHandler

        for handler in server_manager.handlers:
            if isinstance(handler, PhononTTSHandler):
                voice_choices = list(handler.voices)
                if "default" in voice_choices:
                    voice_choices.remove("default")
                    voice_choices.insert(0, "default")
                client_config = replace(client_config, voice=handler.voice, voice_choices=voice_choices)
                break
    client = RealtimeAudioClient(stop_event, client_config)
    return ThreadManager([*server_manager.handlers, client])


def run_pipeline_command(
    command: Literal["serve", "local"],
    argv: Sequence[str],
    *,
    console_options: ConsoleOptions | None = None,
    agent_options: AgentOptions | None = None,
    diarization_options: SwitchOptions = SwitchOptions(),
    livekit_options: SwitchOptions = SwitchOptions(),
) -> None:
    """Run the server alone or compose it with the loopback audio client."""

    args = parse_arguments(argv, command=command)

    from speech_to_speech.pipeline.console import conversation_output

    conversation_only = command == "local" and not (
        args.local_audio_kwargs.verbose or args.local_audio_kwargs.local_audio_print_json
    )
    with conversation_output(conversation_only):
        _run_parsed_pipeline_command(
            command, args, console_options=console_options, agent_options=agent_options,
            diarization_options=diarization_options, livekit_options=livekit_options,
        )


def _run_parsed_pipeline_command(
    command: Literal["serve", "local"],
    args: ParsedArguments,
    *,
    console_options: ConsoleOptions | None = None,
    agent_options: AgentOptions | None = None,
    diarization_options: SwitchOptions | None = None,
    livekit_options: SwitchOptions | None = None,
) -> None:
    """Run a parsed command with its terminal display policy already applied."""

    setup_logger(args.module_kwargs.log_level)
    # Load the console before any model so a missing backend fails fast, and log its
    # integration line now that logging is configured rather than swallowed.
    console_attachment = attachment_for_server(
        console_options,
        "127.0.0.1" if command == "local" else args.realtime_server_kwargs.host,
        args.realtime_server_kwargs.port,
    )
    # Worker switch wiring, before any model loads: --with-diarization maps onto the
    # existing streaming diarization argument, and local worker ASR requires an STT
    # backend definition. Switch-off runs leave both untouched ("off means no footprint").
    if diarization_options is not None and (diarization_options.autostart or diarization_options.explicit):
        apply_diarization_switch(args.module_kwargs, diarization_options.autostart)
    if livekit_options is not None and livekit_options.autostart:
        validate_local_asr_mode(stt_backend_name=args.stt_backend.name)
    # Set the transcript gate and warn before any conversation is processed, so an operator
    # sees the notice ahead of the first turn rather than after content is already logged.
    set_log_transcripts(args.module_kwargs.log_transcripts)
    warn_if_log_transcripts_enabled()

    if args.module_kwargs.num_pipelines < 1:
        raise ValueError(f"--num_pipelines must be >= 1, got {args.module_kwargs.num_pipelines}")

    prepare_all_args(args)
    # On Apple Silicon, all MLX inference serializes through a global lock (utils/mlx_lock.py).
    # The progressive STT path uses a short timeout and drops work under contention, producing
    # a flood of warnings without affecting final transcripts. With a pool, pre-emptively turn
    # it off so logs stay readable; the final STT path is unaffected. Non-darwin platforms
    # don't share this lock, so leave their live transcription alone.
    if args.module_kwargs.num_pipelines > 1 and platform == "darwin" and args.module_kwargs.enable_live_transcription:
        logger.info(
            "MLX contention: --num_pipelines=%d > 1 on Apple Silicon → disabling live transcription "
            "(progressive STT contends on the global MLX lock)",
            args.module_kwargs.num_pipelines,
        )
        args.module_kwargs.enable_live_transcription = False

    stop_event = Event()
    with model_startup_output(command == "local" and console.quiet):
        pipeline_manager = (
            build_local_pipeline(
                args, stop_event, console_attachment=console_attachment,
                livekit_options=livekit_options,
            )
            if command == "local"
            else build_pipeline(
                args,
                stop_event,
                console_attachment=console_attachment,
                agent_options=agent_options,
                livekit_options=livekit_options,
            )
        )

    # Set up graceful shutdown handler
    shutdown_requested = [False]  # Use list for nonlocal mutation

    def signal_handler(_sig: int, _frame: Optional[FrameType]) -> None:
        if not shutdown_requested[0]:
            shutdown_requested[0] = True
            console.print("\n[yellow]Shutting down gracefully...[/yellow]")
            pipeline_manager.stop()
            console.print("[green]✓ Pipeline stopped successfully[/green]")

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    try:
        pipeline_manager.start()
        pipeline_manager.wait()
    except KeyboardInterrupt:
        if not shutdown_requested[0]:
            console.print("\n[yellow]Shutting down gracefully...[/yellow]")
            pipeline_manager.stop()
            console.print("[green]✓ Pipeline stopped successfully[/green]")

    # uvicorn reports a failed bind from inside its own thread, where the
    # SystemExit disappears; the server handler flags it instead.
    for handler in pipeline_manager.handlers:
        if getattr(handler, "startup_failed", False):
            raise StartupError("the Realtime server could not bind its port; console integration aborted.")


def main() -> None:
    """Compatibility entry point for direct module execution."""

    from speech_to_speech.cli import main as cli_main

    cli_main()


if __name__ == "__main__":
    main()
