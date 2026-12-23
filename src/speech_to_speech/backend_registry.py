from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass, field, fields
from importlib import import_module
from queue import Queue
from threading import Event
from typing import Any, Literal

from speech_to_speech.arguments_classes.anthropic_llm_arguments import (
    AnthropicLLMHandlerArguments,
)
from speech_to_speech.arguments_classes.audio_llm_arguments import (
    AudioLLMArguments,
)
from speech_to_speech.arguments_classes.chat_completions_language_model_arguments import (
    ChatCompletionsLanguageModelHandlerArguments,
)
from speech_to_speech.arguments_classes.chat_tts_arguments import ChatTTSHandlerArguments
from speech_to_speech.arguments_classes.cosyvoice_tts_arguments import CosyVoiceTTSHandlerArguments
from speech_to_speech.arguments_classes.dashscope_llm_arguments import (
    DashScopeLLMHandlerArguments,
)
from speech_to_speech.arguments_classes.dashscope_stt_arguments import (
    DashScopeSTTHandlerArguments,
)
from speech_to_speech.arguments_classes.dashscope_tts_arguments import (
    DashScopeTTSHandlerArguments,
)
from speech_to_speech.arguments_classes.drama3_tts_arguments import Drama3TTSHandlerArguments
from speech_to_speech.arguments_classes.duplex_kv_language_model_arguments import (
    DuplexKVLanguageModelArguments,
)
from speech_to_speech.arguments_classes.facebookmms_tts_arguments import FacebookMMSTTSHandlerArguments
from speech_to_speech.arguments_classes.faster_whisper_stt_arguments import (
    FasterWhisperSTTHandlerArguments,
)
from speech_to_speech.arguments_classes.gemma4_mmproj_language_model_arguments import (
    Gemma4MmprojLanguageModelArguments,
)
from speech_to_speech.arguments_classes.irodori_tts_arguments import IrodoriTTSHandlerArguments
from speech_to_speech.arguments_classes.kitten_tts_arguments import KittenTTSHandlerArguments
from speech_to_speech.arguments_classes.kokoro_tts_arguments import KokoroTTSHandlerArguments
from speech_to_speech.arguments_classes.language_model_arguments import (
    LanguageModelHandlerArguments,
    MLXLanguageModelHandlerArguments,
)
from speech_to_speech.arguments_classes.moshi_llm_arguments import (
    MoshiHandlerArguments,
)
from speech_to_speech.arguments_classes.minimax_tts_arguments import MiniMaxTTSHandlerArguments
from speech_to_speech.arguments_classes.mlx_audio_whisper_arguments import (
    MLXAudioWhisperSTTHandlerArguments,
)
from speech_to_speech.arguments_classes.nemotron_streaming_stt_arguments import (
    NemotronStreamingSTTHandlerArguments,
)
from speech_to_speech.arguments_classes.omnivoice_tts_arguments import OmniVoiceTTSHandlerArguments
from speech_to_speech.arguments_classes.openai_realtime_stt_arguments import OpenAIRealtimeSTTHandlerArguments
from speech_to_speech.arguments_classes.openai_stt_arguments import OpenAICompatibleSTTHandlerArguments
from speech_to_speech.arguments_classes.openai_tts_arguments import OpenAICompatibleTTSHandlerArguments
from speech_to_speech.arguments_classes.orukeet_stt_arguments import OrukeetSTTHandlerArguments
from speech_to_speech.arguments_classes.paraformer_stt_arguments import ParaformerSTTHandlerArguments
from speech_to_speech.arguments_classes.parakeet_tdt_arguments import (
    ParakeetTDTSTTHandlerArguments,
)
from speech_to_speech.arguments_classes.parakeet_unified_stt_arguments import (
    ParakeetUnifiedSTTHandlerArguments,
)
from speech_to_speech.arguments_classes.phonon_tts_arguments import PhononTTSHandlerArguments
from speech_to_speech.arguments_classes.pocket_tts_arguments import PocketTTSHandlerArguments
from speech_to_speech.arguments_classes.qwen3_asr_stt_arguments import Qwen3ASRSTTHandlerArguments
from speech_to_speech.arguments_classes.qwen3_tts_arguments import Qwen3TTSHandlerArguments
from speech_to_speech.arguments_classes.responses_api_language_model_arguments import (
    ResponsesApiLanguageModelHandlerArguments,
)
from speech_to_speech.arguments_classes.firered_asr2_aed_stt_arguments import FireRedASR2AEDSTTHandlerArguments
from speech_to_speech.arguments_classes.firered_tts3_arguments import FireRedTTS3HandlerArguments
from speech_to_speech.arguments_classes.sense_voice_stt_arguments import SenseVoiceSTTHandlerArguments
from speech_to_speech.arguments_classes.supertonic_tts_arguments import SupertonicTTSHandlerArguments
from speech_to_speech.arguments_classes.vad_arguments import VADHandlerArguments
from speech_to_speech.arguments_classes.vllm_realtime_stt_arguments import VLLMRealtimeSTTHandlerArguments
from speech_to_speech.arguments_classes.voxcpm_tts_arguments import VoxCPMTTSHandlerArguments
from speech_to_speech.arguments_classes.whisper_stt_arguments import WhisperSTTHandlerArguments
from speech_to_speech.arguments_classes.zerogpu_arguments import (
    ZeroGPULLMArguments,
    ZeroGPUSTTArguments,
    ZeroGPUTTSArguments,
)
from speech_to_speech.model_registry import ModelCard, bind_model_cards
from speech_to_speech.pipeline.cancel_scope import CancelScope
from speech_to_speech.pipeline.speculative_turns import SpeculativeTurnTracker

# "vad" is registered for the catalog/assembly work (M2); the startup
# assembler still constructs VADHandler directly.
BackendKind = Literal["stt", "llm", "tts", "vad"]
BackendConfig = dict[str, Any]

logger = logging.getLogger(__name__)


@dataclass
class EmptyBackendArguments:
    """Argument placeholder for a backend with no backend-specific options."""


@dataclass(frozen=True)
class VoiceCapability:
    """Voice-source support declared by a TTS backend.

    This is the single source of truth for which voice sources (builtin /
    clone / design) a backend accepts and which config field each role maps
    to. Console derives its ``/voices/backends`` catalog and the per-source
    config patches from these declarations, so a declared field that does not
    exist on the backend's arguments class is a bug (caught by tests).

    ``session_voice_sources`` lists the sources the session layer can express
    through its single ``audio.output.voice`` string (spec §6.4). A source
    absent here cannot be bound per-session (``bind?target=session`` returns
    ``no_session_voice``); draft binding remains available and writes the
    full field set. The runtime handler decides whether it accepts the value,
    so a source listed here must be honoured by the handler's session-voice
    override — the declaration must not drift from handler behaviour.

    ``builtin_voices`` is a best-effort hint list for backends with a stable
    set of built-in voice names (qwen3, kokoro). It is informational only —
    the runtime handler always validates the name against its own checkpoint.
    An empty tuple means "unknown at registry-import time; the console
    should show a free-text input instead of a dropdown".
    ``builtin_voice_hint`` is a human-readable note shown in the console UI
    to guide free-text input when no list is available.
    """

    supported_sources: tuple[str, ...] = ()
    bindings: dict[str, dict[str, str]] = field(default_factory=dict)
    supports_precompute: bool = False
    clear_speaker_on_clone: str | None = None
    session_voice_sources: tuple[str, ...] = ()
    notes: str = ""
    builtin_voices: tuple[str, ...] = ()
    builtin_voice_hint: str = ""


@dataclass(frozen=True)
class BackendCapabilities:
    """Construction details that affect stage composition, not backend selection."""

    bypasses_transcription_notifier: bool = False
    supports_audio_input: bool = False
    supports_llm_proxy: bool = False
    streams_audio_chunks: bool = False
    voice: VoiceCapability = field(default_factory=VoiceCapability)


@dataclass(frozen=True)
class HandlerContext:
    """Pipeline-local state made available to every registered factory."""

    stop_event: Event
    queue_in: Queue[Any]
    queue_out: Queue[Any]
    text_output_queue: Queue[Any]
    should_listen: Event
    cancel_scope: CancelScope
    speculative_turns: SpeculativeTurnTracker
    pipeline_index: int
    sample_rate: int
    enable_live_transcription: bool
    live_transcription_update_interval: float
    detect_llm_output_language: bool = False


HandlerFactory = Callable[[HandlerContext, Mapping[str, Any]], Any]
ConfigNormalizer = Callable[[Any], BackendConfig]


@dataclass(frozen=True)
class BackendSpec:
    """Static construction metadata for one built-in backend."""

    name: str
    kind: BackendKind
    config_type: type[Any]
    create_handler: HandlerFactory
    config_prefix: str | None = None
    normalize_config: ConfigNormalizer | None = None
    required_extra: str | None = None
    capabilities: BackendCapabilities = field(default_factory=BackendCapabilities)
    # Inline cards are registered by bind_model_cards() at import time; ids must not duplicate builtin card ids.
    models: tuple[ModelCard, ...] = ()
    # Per-backend VRAM estimate in MiB (optional). None means "unknown / contributes 0";
    # collect_diagnostics sums known estimates against DEFAULT_PIPELINE_VRAM_GB (§4.4).
    vram_mb: int | None = None

    def normalize(self, config: Any) -> BackendConfig:
        if not isinstance(config, self.config_type):
            raise TypeError(f"Backend {self.name!r} expects {self.config_type.__name__}, got {type(config).__name__}.")
        normalizer = self.normalize_config
        if normalizer is not None:
            return normalizer(config)
        return normalize_dataclass_config(config, self.config_prefix)


@dataclass(frozen=True)
class BackendSelection:
    """A selected registry entry and its normalized configuration."""

    spec: BackendSpec
    config: BackendConfig

    @property
    def name(self) -> str:
        return self.spec.name

    @property
    def kind(self) -> BackendKind:
        return self.spec.kind

    def copy_for_pipeline(self) -> BackendSelection:
        return BackendSelection(self.spec, deepcopy(self.config))


def normalize_dataclass_config(config: Any, prefix: str | None = None) -> BackendConfig:
    """Return handler kwargs without mutating the parsed argument dataclass."""

    normalized: BackendConfig = {}
    generation: BackendConfig = {}
    marker = f"{prefix}_" if prefix else None

    for config_field in fields(config):
        name = config_field.name
        value = deepcopy(getattr(config, name))
        if marker and name.startswith(marker):
            name = name[len(marker) :]
        if name == "gen_kwargs" and isinstance(value, Mapping):
            generation.update(value)
        elif name.startswith("gen_"):
            generation[name[len("gen_") :]] = value
        else:
            normalized[name] = value

    normalized["gen_kwargs"] = generation
    return normalized


# 2026-12-22 参数名通用化：各 stage 的共享字段（dataclass 字段名 → handler kwarg）。
# 共享字段统一带 stage 前缀（stt_/tts_）或为 LLM 裸名；normalize 时显式映射，
# 不做前缀猜测，避免误剥基类 llm_current_date 等通用字段。
STT_STAGE_FIELDS = {
    "stt_model_name": "model_name",
    "stt_device": "device",
    "stt_language": "language",
    "stt_base_url": "base_url",
    "stt_api_key": "api_key",
}
TTS_STAGE_FIELDS = {
    "tts_model_name": "model_name",
    "tts_device": "device",
    "tts_language": "language",
    "tts_base_url": "base_url",
    "tts_api_key": "api_key",
}


def make_stage_normalizer(
    prefix: str | None,
    stage_fields: dict[str, str] | None = None,
    *,
    drop: tuple[str, ...] = (),
    renames: dict[str, str] | None = None,
) -> ConfigNormalizer:
    """构造 normalize_config：stage 共享字段显式映射优先，其余剥 {prefix}_。"""

    stage_map = dict(stage_fields or {})
    rename_map = dict(renames or {})

    def _normalize(config: Any) -> BackendConfig:
        normalized: BackendConfig = {}
        generation: BackendConfig = {}
        marker = f"{prefix}_" if prefix else None
        for config_field in fields(config):
            name = config_field.name
            value = deepcopy(getattr(config, name))
            if name in stage_map:
                name = stage_map[name]
            elif marker and name.startswith(marker):
                name = name[len(marker) :]
            name = rename_map.get(name, name)
            if name == "gen_kwargs" and isinstance(value, Mapping):
                generation.update(value)
            elif name.startswith("gen_"):
                generation[name[len("gen_") :]] = value
            elif name in drop:
                continue
            else:
                normalized[name] = value
        normalized["gen_kwargs"] = generation
        return normalized

    return _normalize


def build_backend_registry(kind: BackendKind, specs: Iterable[BackendSpec]) -> dict[str, BackendSpec]:
    """Build an explicit registry and reject ambiguous entries eagerly."""

    registry: dict[str, BackendSpec] = {}
    for spec in specs:
        if spec.kind != kind:
            raise ValueError(f"Backend {spec.name!r} has kind {spec.kind!r}; expected {kind!r}.")
        if spec.name in registry:
            raise ValueError(f"Duplicate {kind} backend name: {spec.name!r}.")
        registry[spec.name] = spec
    return registry


def _optional_dependency_error(selection: BackendSelection, exc: BaseException) -> ImportError | None:
    extra = selection.spec.required_extra
    if extra is None:
        return None
    return ImportError(
        f"Backend {selection.name!r} ({selection.kind}) requires optional dependencies. "
        f'Install them with `pip install "speech-to-speech[{extra}]"`. '
        f"Original import error: {exc}"
    )


def create_backend_handler(selection: BackendSelection, context: HandlerContext) -> Any:
    """Construct a handler and turn lazy dependency failures into actionable errors."""

    try:
        return selection.spec.create_handler(context, selection.config)
    except ImportError as exc:
        dependency_error = _optional_dependency_error(selection, exc)
        if dependency_error is None:
            raise
        raise dependency_error from exc


def _load_handler(module_name: str, class_name: str) -> type[Any]:
    try:
        module = import_module(module_name)
    except RuntimeError as exc:
        # Some optional packages fail at import time with RuntimeError rather
        # than ImportError when a native dependency is unavailable.
        raise ImportError(f"Could not import backend module {module_name!r}: {exc}") from exc
    return getattr(module, class_name)


def _simple_handler_factory(
    module_name: str,
    class_name: str,
    *,
    setup_should_listen: bool = False,
    attach_speculative_turns: bool = False,
    context_kwargs: bool = False,
    pass_assistant_language_flag: bool = False,
) -> HandlerFactory:
    def create(context: HandlerContext, config: Mapping[str, Any]) -> Any:
        handler_class = _load_handler(module_name, class_name)
        setup_kwargs = dict(config)
        if context_kwargs:
            setup_kwargs.update(
                cancel_scope=context.cancel_scope,
                speculative_turns=context.speculative_turns,
            )
        if pass_assistant_language_flag:
            setup_kwargs["detect_llm_output_language"] = context.detect_llm_output_language
        handler = handler_class(
            context.stop_event,
            queue_in=context.queue_in,
            queue_out=context.queue_out,
            setup_args=(context.should_listen,) if setup_should_listen else (),
            setup_kwargs=setup_kwargs,
        )
        if attach_speculative_turns:
            handler.speculative_turns = context.speculative_turns
        return handler

    return create


def _create_audio_input(context: HandlerContext, _config: Mapping[str, Any]) -> Any:
    handler_class = _load_handler("speech_to_speech.LLM.audio_input_notifier", "AudioInputNotifier")
    return handler_class(
        context.stop_event,
        queue_in=context.queue_in,
        queue_out=context.queue_out,
        setup_kwargs={
            "sample_rate": context.sample_rate,
            "speculative_turns": context.speculative_turns,
            "text_output_queue": context.text_output_queue,
        },
    )


def _create_parakeet(context: HandlerContext, config: Mapping[str, Any]) -> Any:
    handler_class = _load_handler("speech_to_speech.STT.parakeet_tdt_handler", "ParakeetTDTSTTHandler")
    setup_kwargs = {
        **config,
        "enable_live_transcription": context.enable_live_transcription,
        "live_transcription_update_interval": context.live_transcription_update_interval,
    }
    handler = handler_class(
        context.stop_event,
        queue_in=context.queue_in,
        queue_out=context.queue_out,
        setup_kwargs=setup_kwargs,
    )
    handler.speculative_turns = context.speculative_turns
    return handler


def _create_orukeet(context: HandlerContext, config: Mapping[str, Any]) -> Any:
    return _simple_handler_factory(
        "speech_to_speech.STT.nemo_asr_handler",
        "NemoASRSTTHandler",
        attach_speculative_turns=True,
    )(context, {**config, "detect_language_from_text": True})


def _create_openai_tts(context: HandlerContext, config: Mapping[str, Any]) -> Any:
    handler_class = _load_handler(
        "speech_to_speech.TTS.openai_compatible_handler",
        "OpenAICompatibleTTSHandler",
    )
    return handler_class(
        context.stop_event,
        queue_in=context.queue_in,
        queue_out=context.queue_out,
        setup_args=(context.should_listen,),
        setup_kwargs={
            **config,
            "cancel_scope": context.cancel_scope,
            "speculative_turns": context.speculative_turns,
            "detect_llm_output_language": context.detect_llm_output_language,
        },
    )


def _create_streaming_stt(class_name: str) -> HandlerFactory:
    def create(context: HandlerContext, config: Mapping[str, Any]) -> Any:
        handler_class = _load_handler("speech_to_speech.STT.streaming_handler", class_name)
        setup_kwargs = dict(config)
        setup_kwargs.pop("gen_kwargs", None)
        return handler_class(
            context.stop_event,
            queue_in=context.queue_in,
            queue_out=context.queue_out,
            setup_kwargs={
                **setup_kwargs,
                "speculative_turns": context.speculative_turns,
                "pipeline_index": context.pipeline_index,
            },
        )

    return create


def _create_local_llm(backend: Literal["transformers", "mlx-lm"]) -> HandlerFactory:
    def create(context: HandlerContext, config: Mapping[str, Any]) -> Any:
        setup_kwargs = dict(config)
        is_vlm = setup_kwargs.pop("is_vlm", False)
        if backend == "mlx-lm":
            setup_kwargs["backend"] = "mlx"
        setup_kwargs.update(
            cancel_scope=context.cancel_scope,
            speculative_turns=context.speculative_turns,
        )
        class_name = "VisionLanguageModelHandler" if is_vlm else "LanguageModelHandler"
        handler_class = _load_handler("speech_to_speech.LLM.language_model", class_name)
        return handler_class(
            context.stop_event,
            queue_in=context.queue_in,
            queue_out=context.queue_out,
            setup_kwargs=setup_kwargs,
        )

    return create


STT_BACKENDS = build_backend_registry(
    "stt",
    [
        BackendSpec(
            "zerogpu",
            "stt",
            ZeroGPUSTTArguments,
            _simple_handler_factory(
                "speech_to_speech.STT.zerogpu_handler",
                "ZeroGPUSTTHandler",
                attach_speculative_turns=True,
            ),
            config_prefix="zerogpu_stt",
            normalize_config=make_stage_normalizer("zerogpu_stt", STT_STAGE_FIELDS),
            required_extra="zerogpu",
        ),
        BackendSpec(
            "none",
            "stt",
            EmptyBackendArguments,
            _create_audio_input,
            capabilities=BackendCapabilities(bypasses_transcription_notifier=True),
        ),
        BackendSpec(
            "whisper",
            "stt",
            WhisperSTTHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.STT.whisper_stt_handler",
                "WhisperSTTHandler",
                attach_speculative_turns=True,
            ),
            config_prefix="stt",
            normalize_config=make_stage_normalizer("stt", STT_STAGE_FIELDS),
        ),
        BackendSpec(
            "whisper-mlx",
            "stt",
            WhisperSTTHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.STT.lightning_whisper_mlx_handler",
                "LightningWhisperSTTHandler",
                attach_speculative_turns=True,
            ),
            config_prefix="stt",
            normalize_config=make_stage_normalizer("stt", STT_STAGE_FIELDS),
            required_extra="whisper-mlx",
        ),
        BackendSpec(
            "mlx-audio-whisper",
            "stt",
            MLXAudioWhisperSTTHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.STT.mlx_audio_whisper_handler",
                "MLXAudioWhisperSTTHandler",
                attach_speculative_turns=True,
            ),
            config_prefix="mlx_audio_whisper",
            normalize_config=make_stage_normalizer("mlx_audio_whisper", STT_STAGE_FIELDS),
        ),
        BackendSpec(
            "faster-whisper",
            "stt",
            FasterWhisperSTTHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.STT.faster_whisper_handler",
                "FasterWhisperSTTHandler",
                attach_speculative_turns=True,
            ),
            config_prefix="faster_whisper_stt",
            normalize_config=make_stage_normalizer("faster_whisper_stt", STT_STAGE_FIELDS),
            required_extra="faster-whisper",
        ),
        BackendSpec(
            "parakeet-tdt",
            "stt",
            ParakeetTDTSTTHandlerArguments,
            _create_parakeet,
            config_prefix="parakeet_tdt",
            normalize_config=make_stage_normalizer("parakeet_tdt", STT_STAGE_FIELDS),
        ),
        BackendSpec(
            "parakeet-unified",
            "stt",
            ParakeetUnifiedSTTHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.STT.nemo_asr_handler",
                "NemoASRSTTHandler",
                attach_speculative_turns=True,
            ),
            config_prefix="parakeet_unified",
            normalize_config=make_stage_normalizer("parakeet_unified", STT_STAGE_FIELDS),
            required_extra="nemo",
        ),
        BackendSpec(
            "nemotron-streaming",
            "stt",
            NemotronStreamingSTTHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.STT.nemo_asr_handler",
                "NemoASRSTTHandler",
                attach_speculative_turns=True,
            ),
            config_prefix="nemotron_streaming",
            normalize_config=make_stage_normalizer("nemotron_streaming", STT_STAGE_FIELDS),
            required_extra="nemo",
        ),
        BackendSpec(
            "orukeet",
            "stt",
            OrukeetSTTHandlerArguments,
            _create_orukeet,
            config_prefix="orukeet",
            normalize_config=make_stage_normalizer("orukeet", STT_STAGE_FIELDS),
            required_extra="nemo",
        ),
        BackendSpec(
            "paraformer",
            "stt",
            ParaformerSTTHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.STT.paraformer_handler",
                "ParaformerSTTHandler",
                attach_speculative_turns=True,
            ),
            config_prefix="paraformer_stt",
            normalize_config=make_stage_normalizer("paraformer_stt", STT_STAGE_FIELDS),
            required_extra="paraformer",
        ),
        BackendSpec(
            "sense-voice",
            "stt",
            SenseVoiceSTTHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.STT.sense_voice_handler",
                "SenseVoiceSTTHandler",
                attach_speculative_turns=True,
            ),
            config_prefix="sense_voice_stt",
            normalize_config=make_stage_normalizer("sense_voice_stt", STT_STAGE_FIELDS),
            required_extra="sensevoice",
        ),
        BackendSpec(
            "qwen3-asr",
            "stt",
            Qwen3ASRSTTHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.STT.qwen3_asr_handler",
                "Qwen3ASRSTTHandler",
                attach_speculative_turns=True,
            ),
            config_prefix="qwen3_asr",
            normalize_config=make_stage_normalizer("qwen3_asr", STT_STAGE_FIELDS),
        ),
        BackendSpec(
            "firered-asr2-aed",
            "stt",
            FireRedASR2AEDSTTHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.STT.firered_asr2_handler",
                "FireRedASR2Handler",
                attach_speculative_turns=True,
            ),
            config_prefix="firered_asr2_aed",
            normalize_config=make_stage_normalizer("firered_asr2_aed", STT_STAGE_FIELDS),
            # 官方没有 pip 包（git clone + pip install --no-deps），不能声明 extra；
            # 依赖缺失的提示由 handler 的 ImportError 给出。
            # 2026-11-29 实测（RTX 5070 Ti 12GB Laptop，fp16，2.3s 中文音频）：
            # torch.cuda.max_memory_allocated 峰值 2250 MiB。
            vram_mb=2250,
        ),
        BackendSpec(
            "openai",
            "stt",
            OpenAICompatibleSTTHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.STT.openai_compatible_handler",
                "OpenAICompatibleSTTHandler",
                attach_speculative_turns=True,
            ),
            config_prefix="openai_stt",
            normalize_config=make_stage_normalizer("openai_stt", STT_STAGE_FIELDS),
        ),
        BackendSpec(
            "openai-realtime",
            "stt",
            OpenAIRealtimeSTTHandlerArguments,
            _create_streaming_stt("OpenAIRealtimeSTTHandler"),
            config_prefix="openai_realtime_stt",
            normalize_config=make_stage_normalizer("openai_realtime_stt", STT_STAGE_FIELDS),
            capabilities=BackendCapabilities(streams_audio_chunks=True),
        ),
        BackendSpec(
            "vllm-realtime",
            "stt",
            VLLMRealtimeSTTHandlerArguments,
            _create_streaming_stt("VLLMRealtimeSTTHandler"),
            config_prefix="vllm_realtime_stt",
            normalize_config=make_stage_normalizer("vllm_realtime_stt", STT_STAGE_FIELDS),
            capabilities=BackendCapabilities(streams_audio_chunks=True),
        ),
        BackendSpec(
            "dashscope",
            "stt",
            DashScopeSTTHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.STT.dashscope_compatible_handler",
                "DashScopeSTTHandler",
                attach_speculative_turns=True,
            ),
            config_prefix="dashscope_stt",
            normalize_config=make_stage_normalizer("dashscope_stt", STT_STAGE_FIELDS),
            capabilities=BackendCapabilities(
                bypasses_transcription_notifier=False,
                supports_audio_input=False,
            ),
        ),
    ],
)

LLM_BACKENDS = build_backend_registry(
    "llm",
    [
        BackendSpec(
            "zerogpu",
            "llm",
            ZeroGPULLMArguments,
            _simple_handler_factory(
                "speech_to_speech.LLM.zerogpu_handler",
                "ZeroGPULLMHandler",
                context_kwargs=True,
            ),
            config_prefix="zerogpu_llm",
            required_extra="zerogpu",
        ),
        BackendSpec(
            "transformers",
            "llm",
            LanguageModelHandlerArguments,
            _create_local_llm("transformers"),
            config_prefix="llm",
        ),
        BackendSpec(
            "mlx-lm",
            "llm",
            MLXLanguageModelHandlerArguments,
            _create_local_llm("mlx-lm"),
            config_prefix="llm",
            required_extra="mlx-lm",
        ),
        BackendSpec(
            "responses-api",
            "llm",
            ResponsesApiLanguageModelHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.LLM.responses_api_language_model",
                "ResponsesApiModelHandler",
                context_kwargs=True,
            ),
            config_prefix="responses_api",
            capabilities=BackendCapabilities(supports_llm_proxy=True),
        ),
        BackendSpec(
            "chat-completions",
            "llm",
            ChatCompletionsLanguageModelHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.LLM.chat_completions_language_model",
                "ChatCompletionsApiModelHandler",
                context_kwargs=True,
            ),
            config_prefix="responses_api",
            capabilities=BackendCapabilities(supports_audio_input=True, supports_llm_proxy=True),
        ),
        BackendSpec(
            "dashscope",
            "llm",
            DashScopeLLMHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.LLM.dashscope_compatible_llm_handler",
                "DashScopeLLMHandler",
                context_kwargs=True,
            ),
            config_prefix="dashscope_llm",
            capabilities=BackendCapabilities(supports_audio_input=True, supports_llm_proxy=True),
        ),
        BackendSpec(
            "anthropic",
            "llm",
            AnthropicLLMHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.LLM.anthropic_compatible_llm_handler",
                "AnthropicLLMHandler",
                context_kwargs=True,
            ),
            config_prefix="anthropic_llm",
            normalize_config=make_stage_normalizer("anthropic_llm", drop={"base_url"}),
            capabilities=BackendCapabilities(supports_audio_input=False, supports_llm_proxy=True),
        ),
        BackendSpec(
            "audio-llm",
            "llm",
            AudioLLMArguments,
            _simple_handler_factory(
                "speech_to_speech.LLM.audio_llm_handler",
                "AudioLLMHandler",
                context_kwargs=True,
            ),
            config_prefix="audio_llm",
            capabilities=BackendCapabilities(supports_audio_input=True, supports_llm_proxy=True),
        ),
        BackendSpec(
            "moshi",
            "llm",
            MoshiHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.LLM.moshi_handler",
                "MoshiHandler",
                context_kwargs=True,
            ),
            config_prefix="moshi_llm",
            normalize_config=make_stage_normalizer("moshi_llm", renames={"llm_device": "device"}),
            capabilities=BackendCapabilities(
                supports_audio_input=True,
                streams_audio_chunks=True,
                bypasses_transcription_notifier=True,
            ),
        ),
        BackendSpec(
            "duplex-kv",
            "llm",
            DuplexKVLanguageModelArguments,
            _simple_handler_factory(
                "speech_to_speech.LLM.duplex_kv_language_model_handler",
                "DuplexKVLanguageModelHandler",
                context_kwargs=True,
            ),
            capabilities=BackendCapabilities(supports_audio_input=False, supports_llm_proxy=False),
        ),
        BackendSpec(
            "gemma4-mmproj",
            "llm",
            Gemma4MmprojLanguageModelArguments,
            _simple_handler_factory(
                "speech_to_speech.LLM.gemma4_mmproj_language_model_handler",
                "Gemma4MmprojLanguageModelHandler",
                context_kwargs=True,
            ),
            capabilities=BackendCapabilities(supports_audio_input=True, supports_llm_proxy=False),
        ),
    ],
)

TTS_BACKENDS = build_backend_registry(
    "tts",
    [
        BackendSpec(
            "zerogpu",
            "tts",
            ZeroGPUTTSArguments,
            _simple_handler_factory(
                "speech_to_speech.TTS.zerogpu_handler",
                "ZeroGPUTTSHandler",
                setup_should_listen=True,
                context_kwargs=True,
                pass_assistant_language_flag=True,
            ),
            config_prefix="zerogpu_tts",
            normalize_config=make_stage_normalizer("zerogpu_tts", TTS_STAGE_FIELDS),
            required_extra="zerogpu",
        ),
        BackendSpec(
            "chatTTS",
            "tts",
            ChatTTSHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.TTS.chatTTS_handler",
                "ChatTTSHandler",
                setup_should_listen=True,
                context_kwargs=True,
            ),
            config_prefix="chat_tts",
            normalize_config=make_stage_normalizer("chat_tts", TTS_STAGE_FIELDS),
            required_extra="chattts",
        ),
        BackendSpec(
            "facebookMMS",
            "tts",
            FacebookMMSTTSHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.TTS.facebookmms_handler",
                "FacebookMMSTTSHandler",
                setup_should_listen=True,
                context_kwargs=True,
            ),
            normalize_config=make_stage_normalizer("facebook_mms", TTS_STAGE_FIELDS),
        ),
        BackendSpec(
            "omnivoice",
            "tts",
            OmniVoiceTTSHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.TTS.omnivoice_handler",
                "OmniVoiceTTSHandler",
                setup_should_listen=True,
                context_kwargs=True,
            ),
            config_prefix="omnivoice",
            normalize_config=make_stage_normalizer("omnivoice", TTS_STAGE_FIELDS),
            required_extra="omnivoice",
        ),
        BackendSpec(
            "cosyvoice2",
            "tts",
            CosyVoiceTTSHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.TTS.cosyvoice_handler",
                "CosyVoiceTTSHandler",
                setup_should_listen=True,
                context_kwargs=True,
            ),
            config_prefix="cosyvoice_tts",
            normalize_config=make_stage_normalizer("cosyvoice_tts", TTS_STAGE_FIELDS),
            required_extra="cosyvoice2",
        ),
        BackendSpec(
            "pocket",
            "tts",
            PocketTTSHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.TTS.pocket_tts_handler",
                "PocketTTSHandler",
                setup_should_listen=True,
                context_kwargs=True,
            ),
            config_prefix="pocket_tts",
            normalize_config=make_stage_normalizer("pocket_tts", TTS_STAGE_FIELDS),
            required_extra="pocket",
        ),
        BackendSpec(
            "phonon",
            "tts",
            PhononTTSHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.TTS.phonon_tts_handler",
                "PhononTTSHandler",
                setup_should_listen=True,
                context_kwargs=True,
            ),
            config_prefix="phonon_tts",
            normalize_config=make_stage_normalizer("phonon_tts", TTS_STAGE_FIELDS),
            required_extra="phonon",
        ),
        BackendSpec(
            "kokoro",
            "tts",
            KokoroTTSHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.TTS.kokoro_handler",
                "KokoroTTSHandler",
                setup_should_listen=True,
                context_kwargs=True,
            ),
            config_prefix="kokoro",
            normalize_config=make_stage_normalizer("kokoro", TTS_STAGE_FIELDS),
            required_extra="kokoro",
            capabilities=BackendCapabilities(
                voice=VoiceCapability(
                    supported_sources=("builtin",),
                    bindings={"builtin": {"speaker": "kokoro_voice", "language": "kokoro_lang_code"}},
                    session_voice_sources=("builtin",),
                    builtin_voices=(
                        "af_sky", "af_bella", "af_nicole", "af_sarah", "af_adams",
                        "am_michael", "am_fenrir", "am_liam", "am_onyx", "am_puck",
                        "bf_emma", "bf_isabella", "bm_george", "bm_lewis", "bm_daniel",
                    ),
                    builtin_voice_hint="Pick one of Kokoro's checkpoint voices (af_* / am_* / bf_* / bm_*).",
                )
            ),
        ),
        BackendSpec(
            "kitten",
            "tts",
            KittenTTSHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.TTS.kitten_tts_handler",
                "KittenTTSHandler",
                setup_should_listen=True,
                context_kwargs=True,
            ),
            config_prefix="kitten",
            normalize_config=make_stage_normalizer("kitten", TTS_STAGE_FIELDS),
            required_extra="kitten",
        ),
        BackendSpec(
            "qwen3",
            "tts",
            Qwen3TTSHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.TTS.qwen3_tts_handler",
                "Qwen3TTSHandler",
                setup_should_listen=True,
                context_kwargs=True,
                pass_assistant_language_flag=True,
            ),
            config_prefix="qwen3_tts",
            normalize_config=make_stage_normalizer("qwen3_tts", TTS_STAGE_FIELDS),
            capabilities=BackendCapabilities(
                voice=VoiceCapability(
                    supported_sources=("builtin", "clone", "design"),
                    bindings={
                        "builtin": {"speaker": "qwen3_tts_speaker"},
                        "clone": {
                            "refAudio": "qwen3_tts_ref_audio",
                            "refText": "qwen3_tts_ref_text",
                            "refSpk": "qwen3_tts_ref_spk",
                            "refRvq": "qwen3_tts_ref_rvq",
                        },
                        "design": {"instruct": "qwen3_tts_instruct"},
                    },
                    supports_precompute=True,
                    clear_speaker_on_clone="qwen3_tts_speaker",
                    session_voice_sources=("builtin", "clone", "design"),
                    notes="ggml falls back to ref_audio",
                    builtin_voices=("Aiden", "Cherry", "Ethan", "Fiona"),
                    builtin_voice_hint="Qwen3-TTS built-in voices come from the checkpoint; these 4 are present in the default ggml bundle.",
                )
            ),
        ),
        BackendSpec(
            "openai",
            "tts",
            OpenAICompatibleTTSHandlerArguments,
            _create_openai_tts,
            config_prefix="openai_tts",
            normalize_config=make_stage_normalizer("openai_tts", TTS_STAGE_FIELDS),
            capabilities=BackendCapabilities(
                voice=VoiceCapability(
                    supported_sources=("builtin", "design"),
                    bindings={
                        "builtin": {"speaker": "openai_tts_voice"},
                        "design": {
                            "instruct": "openai_tts_instructions",
                            "taskType": "openai_tts_task_type",
                        },
                    },
                    session_voice_sources=("builtin", "design"),
                    notes="console label: openai_compatible",
                    builtin_voices=("alloy", "echo", "fable", "onyx", "nova", "shimmer"),
                    builtin_voice_hint="Standard OpenAI TTS voices. Other providers (ElevenLabs, MiniMax, etc.) may accept arbitrary strings — use free-text when needed.",
                )
            ),
        ),
        BackendSpec(
            "drama3",
            "tts",
            Drama3TTSHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.TTS.drama3_handler",
                "Drama3TTSHandler",
                setup_should_listen=True,
                context_kwargs=True,
            ),
            config_prefix="drama3",
            normalize_config=make_stage_normalizer("drama3", TTS_STAGE_FIELDS),
        ),
        BackendSpec(
            "irodori",
            "tts",
            IrodoriTTSHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.TTS.irodori_tts_handler",
                "IrodoriTTSHandler",
                setup_should_listen=True,
                context_kwargs=True,
            ),
            config_prefix="irodori",
            normalize_config=make_stage_normalizer("irodori", TTS_STAGE_FIELDS),
        ),
        BackendSpec(
            "minimax",
            "tts",
            MiniMaxTTSHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.TTS.minimax_tts_handler",
                "MiniMaxTTSHandler",
                setup_should_listen=True,
                context_kwargs=True,
            ),
            config_prefix="minimax_tts",
            normalize_config=make_stage_normalizer("minimax_tts", TTS_STAGE_FIELDS),
        ),
        BackendSpec(
            "supertonic",
            "tts",
            SupertonicTTSHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.TTS.supertonic_tts_handler",
                "SupertonicTTSHandler",
                setup_should_listen=True,
                context_kwargs=True,
            ),
            config_prefix="supertonic_tts",
            normalize_config=make_stage_normalizer("supertonic_tts", TTS_STAGE_FIELDS),
            required_extra="supertonic",
        ),
        BackendSpec(
            "voxcpm",
            "tts",
            VoxCPMTTSHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.TTS.voxcpm_tts_handler",
                "VoxCPMTTSHandler",
                setup_should_listen=True,
                context_kwargs=True,
            ),
            config_prefix="voxcpm_tts",
            normalize_config=make_stage_normalizer("voxcpm_tts", TTS_STAGE_FIELDS),
            required_extra="voxcpm",
        ),
        BackendSpec(
            "dashscope",
            "tts",
            DashScopeTTSHandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.TTS.dashscope_compatible_tts_handler",
                "DashScopeTTSHandler",
                setup_should_listen=True,
                context_kwargs=True,
                pass_assistant_language_flag=True,
            ),
            config_prefix="dashscope_tts",
            normalize_config=make_stage_normalizer("dashscope_tts", TTS_STAGE_FIELDS),
        ),
        BackendSpec(
            "firered-tts3",
            "tts",
            FireRedTTS3HandlerArguments,
            _simple_handler_factory(
                "speech_to_speech.TTS.firered_tts_handler",
                "FireRedTTSHandler",
                setup_should_listen=True,
                context_kwargs=True,
            ),
            config_prefix="firered_tts3",
            normalize_config=make_stage_normalizer("firered_tts3", TTS_STAGE_FIELDS),
            # 官方没有 pip 包（git clone + PYTHONPATH），extra 留空；
            # 安装提示由 handler 的 ImportError 给出。
            # 2026-11-29 实测（RTX 5070 Ti 12GB Laptop，bf16 权重）：
            # torch.cuda.memory_allocated 稳态 5863 MiB，合成中峰值逼近整卡。
            vram_mb=5863,
            capabilities=BackendCapabilities(
                voice=VoiceCapability(
                    supported_sources=("clone",),
                    bindings={
                        "clone": {
                            "refAudio": "firered_tts3_ref_audio",
                            "refText": "firered_tts3_ref_text",
                        },
                    },
                    # clone is intentionally NOT session-expressible: its quality
                    # depends on ref_text, which the session layer (single
                    # audio.output.voice string) cannot carry (spec §6.3). Use
                    # draft binding, which writes ref_text into the machine config.
                    session_voice_sources=(),
                    notes="no builtin voices",
                )
            ),
        ),
    ],
)

_VOICE_CAPS_CACHE: dict[str, VoiceCapability] | None = None


def voice_capabilities() -> dict[str, VoiceCapability]:
    """Return ``{backend_name: VoiceCapability}`` for TTS backends that declare voice support.

    Backends without a ``VoiceCapability`` declaration (empty ``supported_sources``)
    are omitted, so callers can treat the result as the catalogued voice-capable set.
    The mapping is computed once and cached for the process lifetime.
    """
    global _VOICE_CAPS_CACHE
    if _VOICE_CAPS_CACHE is None:
        _VOICE_CAPS_CACHE = {
            name: spec.capabilities.voice
            for name, spec in TTS_BACKENDS.items()
            if spec.capabilities.voice.supported_sources
        }
    return _VOICE_CAPS_CACHE


def _create_vad(name: str) -> HandlerFactory:
    """Mirror the startup construction in ``s2s_pipeline._build_handlers``.

    One argument class serves both detectors, so the registry entry decides the
    ``vad`` selector instead of the dataclass default.
    """

    def create(context: HandlerContext, config: Mapping[str, Any]) -> Any:
        handler_class = _load_handler("speech_to_speech.VAD.vad_handler", "VADHandler")
        return handler_class(
            context.stop_event,
            queue_in=context.queue_in,
            queue_out=context.queue_out,
            setup_args=(context.should_listen,),
            setup_kwargs={
                **config,
                "vad": name,
                "text_output_queue": context.text_output_queue,
                "speculative_turns": context.speculative_turns,
            },
        )

    return create


VAD_BACKENDS = build_backend_registry(
    "vad",
    [
        BackendSpec("silero", "vad", VADHandlerArguments, _create_vad("silero")),
        BackendSpec("firered", "vad", VADHandlerArguments, _create_vad("firered"), required_extra="fireredvad"),
    ],
)

bind_model_cards({"stt": STT_BACKENDS, "llm": LLM_BACKENDS, "tts": TTS_BACKENDS})
