"""Pipeline 级参数 — ModuleArguments + Runtime server。

ModuleArguments 继承 Wav2Vec2STVHandlerArguments（viseme 功能）。
"""

import sys
from dataclasses import dataclass, field
from typing import Optional

from speech_to_speech.arguments_classes.w2v_stv_arguments import Wav2Vec2STVHandlerArguments
from speech_to_speech.backend_registry import LLM_BACKENDS, STT_BACKENDS, TTS_BACKENDS


def _meta(**overrides):
    defaults = {
        "help": "", "hot_reloadable": False, "apply_target": "restart",
        "scope": "per-unit", "ui_hints": {"widget": "input", "advanced": False},
    }
    defaults.update(overrides)
    if "hot" in overrides: defaults["hot_reloadable"] = overrides["hot"]
    if "apply" in overrides: defaults["apply_target"] = overrides["apply"]
    return defaults


_AUDIO_INPUT_LLM_BACKENDS = ", ".join(
    name for name, spec in LLM_BACKENDS.items() if spec.capabilities.supports_audio_input
)
_PROXY_LLM_BACKENDS = ", ".join(name for name, spec in LLM_BACKENDS.items() if spec.capabilities.supports_llm_proxy)


@dataclass
class ModuleArguments(Wav2Vec2STVHandlerArguments):
    # ---- 后端选择器（必须重启：切换 backend 意味着换整套 VAD/STT/LLM/TTS 实例）----
    stt: Optional[str] = field(
        default="parakeet-tdt",
        metadata={
            "choices": tuple(STT_BACKENDS),
            "help": "STT backend selector. Use 'none' to bypass STT entirely.",
            "hot_reloadable": False, "apply_target": "restart", "scope": "global",
            "ui_hints": {"widget": "select", "advanced": False},
        },
    )
    llm_backend: Optional[str] = field(
        default_factory=lambda: "mlx-lm" if sys.platform == "darwin" else "transformers",
        metadata={
            "choices": tuple(LLM_BACKENDS),
            "help": "LLM backend selector. Default local inference.",
            "hot_reloadable": False, "apply_target": "restart", "scope": "global",
            "ui_hints": {"widget": "select", "advanced": False},
        },
    )
    tts: Optional[str] = field(
        default="qwen3",
        metadata={
            "choices": tuple(TTS_BACKENDS),
            "help": "TTS backend selector.",
            "hot_reloadable": False, "apply_target": "restart", "scope": "global",
            "ui_hints": {"widget": "select", "advanced": False},
        },
    )
    num_pipelines: int = field(
        default=1,
        metadata={
            "help": "Pipeline pool size = max concurrent sessions.",
            "min": 1, "max": 16,
            "hot_reloadable": False, "apply_target": "restart", "scope": "global",
            "ui_hints": {"widget": "number", "advanced": False},
        },
    )
    device: Optional[str] = field(
        default=None,
        metadata=_meta(help="Override device for all handlers. None = each backend decides.",
                        hot=False, apply="restart", scope="global", ui_hints={"widget": "input", "advanced": True}),
    )
    mac_optimal_settings: bool = field(
        default=False,
        metadata=_meta(help="Apply macOS defaults: parakeet-tdt + mlx-lm + qwen3-tts + mps.",
                        hot=False, apply="restart", scope="global", ui_hints={"widget": "switch", "advanced": True}),
    )

    # ---- Runtime / 进程级（必须重启）----
    log_level: str = field(
        default="info",
        metadata=_meta(help="Logging level: debug / info / warning / error.",
                        hot=False, apply="restart", scope="global",
                        ui_hints={"widget": "select", "advanced": False}),
    )
    log_transcripts: bool = field(
        default=False,
        metadata=_meta(help="Write full user/assistant transcripts to logs.",
                        hot=False, apply="restart", scope="global", ui_hints={"widget": "switch", "advanced": True}),
    )
    torch_num_threads: Optional[int] = field(
        default=None,
        metadata=_meta(help="PyTorch CPU intra-op threads for whole process.",
                        hot=False, apply="restart", scope="global", ui_hints={"widget": "number", "advanced": True}),
    )

    # ---- Pipeline options（大部分不热改，少数可热改）----
    stt_supported_languages: Optional[list[str]] = field(
        default=None,
        metadata=_meta(help="Declare active STT's language coverage when backend can't advertise it.",
                        hot=False, apply="restart", ui_hints={"widget": "textarea", "advanced": True}),
    )
    tts_supported_languages: Optional[list[str]] = field(
        default=None,
        metadata=_meta(help="Declare active TTS's language coverage when backend can't advertise it.",
                        hot=False, apply="restart", ui_hints={"widget": "textarea", "advanced": True}),
    )
    stt_auto_language_supported: Optional[bool] = field(
        default=None,
        metadata=_meta(help="Declare if active STT supports auto language selection.",
                        hot=False, apply="restart", ui_hints={"widget": "switch", "advanced": True}),
    )
    tts_auto_language_supported: Optional[bool] = field(
        default=None,
        metadata=_meta(help="Declare if active TTS supports auto language selection.",
                        hot=False, apply="restart", ui_hints={"widget": "switch", "advanced": True}),
    )
    enable_live_transcription: bool = field(
        default=True,
        metadata=_meta(help="Live transcription display during speech.",
                        hot=True, apply="handler", ui_hints={"widget": "switch", "advanced": False}),
    )
    live_transcription_update_interval: float = field(
        default=0.5,
        metadata={
            "help": "Live transcription update interval (s).",
            "min": 0.05, "max": 10.0,
            "hot_reloadable": True, "apply_target": "handler",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    detect_llm_output_language: bool = field(
        default=False,
        metadata=_meta(help="Detect each assistant chunk's language and pass to TTS.",
                        hot=False, apply="restart", ui_hints={"widget": "switch", "advanced": True}),
    )
    enable_llm_proxy: bool = field(
        default=False,
        metadata=_meta(help="Expose proxy-capable LLM as OpenAI-compatible HTTP endpoint.",
                        hot=False, apply="restart", ui_hints={"widget": "switch", "advanced": True}),
    )
    llm_proxy_connect_timeout_s: float = field(
        default=10.0,
        metadata={
            "help": "LLM proxy upstream connect timeout (s).",
            "min": 1.0, "max": 120.0,
            "hot_reloadable": True, "apply_target": "handler",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )

    # ---- Diarization（必须重启，独立模型加载）----
    diarization: bool = field(
        default=False,
        metadata=_meta(help="Enable speaker-aware conversation with Nemotron 3 Diarization.",
                        hot=False, apply="restart", ui_hints={"widget": "switch", "advanced": True}),
    )
    diarization_model_name: Optional[str] = field(
        default=None,
        metadata=_meta(help="Streaming diarization HF checkpoint.",
                        hot=False, apply="restart", ui_hints={"widget": "input", "advanced": True}),
    )
    diarization_revision: Optional[str] = field(
        default=None,
        metadata=_meta(help="Diarization checkpoint revision.",
                        hot=False, apply="restart", ui_hints={"widget": "input", "advanced": True}),
    )
    diarization_device: str = field(
        default="auto",
        metadata=_meta(help="Diarization device: auto/cuda/cpu/mps/npu.",
                        hot=False, apply="restart", ui_hints={"widget": "select", "advanced": True}),
    )
    diarization_dtype: str = field(
        default="float32",
        metadata={
            "choices": ("float32", "float16", "bfloat16"),
            "help": "Diarization dtype.",
            "hot_reloadable": False, "apply_target": "restart",
            "ui_hints": {"widget": "select", "advanced": True},
        },
    )
    diarization_streaming_mode: str = field(
        default="low_latency",
        metadata={
            "choices": ("low_latency", "very_low_latency", "ultra_low_latency"),
            "help": "Diarization streaming mode.",
            "hot_reloadable": True, "apply_target": "handler",
            "ui_hints": {"widget": "select", "advanced": True},
        },
    )
    diarization_threshold: float = field(
        default=0.5,
        metadata={
            "help": "Speaker activity probability cutoff.",
            "min": 0.0, "max": 1.0,
            "hot_reloadable": True, "apply_target": "handler",
            "ui_hints": {"widget": "slider", "advanced": True},
        },
    )


@dataclass
class RealtimeServerArguments:
    # ---- 服务器监听（必须重启）----
    host: str = field(
        default="127.0.0.1",
        metadata=_meta(help="Bind address. Use 0.0.0.0 to expose on network.",
                        hot=False, apply="restart", scope="global",
                        ui_hints={"widget": "input", "advanced": False}),
    )
    port: int = field(
        default=8765,
        metadata=_meta(help="HTTP/WebSocket server port.",
                        hot=False, apply="restart", scope="global",
                        ui_hints={"widget": "number", "advanced": False}),
    )


@dataclass
class LocalRealtimeServerArguments:
    port: int = field(
        default=8765,
        metadata=_meta(help="Loopback port for local demo audio client.",
                        hot=False, apply="restart", scope="global",
                        ui_hints={"widget": "number", "advanced": True}),
    )
