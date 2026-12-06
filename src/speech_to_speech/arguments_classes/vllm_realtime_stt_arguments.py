from dataclasses import dataclass, field
from typing import Optional

from speech_to_speech.arguments_classes.hotword_support import HotwordSupportMixin


def _meta(**overrides):
    """P0 metadata 辅助：合并 help + P0 新字段，避免每个 field 里写重复结构。"""
    defaults = {
        "help": "",
        "hot_reloadable": False,
        "apply_target": "restart",
        "scope": "per-unit",
        "ui_hints": {"widget": "input", "advanced": False},
    }
    defaults.update(overrides)
    if "hot" in overrides:
        defaults["hot_reloadable"] = overrides["hot"]
    if "apply" in overrides:
        defaults["apply_target"] = overrides["apply"]
    return defaults


@dataclass
class VLLMRealtimeSTTHandlerArguments(HotwordSupportMixin):
    """Connection settings for vLLM's experimental Realtime transcription API."""

    # ---- 远程连接（热改重建 client 即可）----
    vllm_realtime_stt_base_url: str = field(
        default="ws://localhost:8000/v1",
        metadata=_meta(
            help="Base URL for vLLM's Realtime API, including /v1.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    vllm_realtime_stt_api_key: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Optional bearer token for the vLLM endpoint.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    vllm_realtime_stt_model: str = field(
        default="Qwen/Qwen3-ASR-1.7B",
        metadata=_meta(
            help="Realtime-capable model identifier; must match a model served by the vLLM endpoint.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )

    # ---- 会话/音频参数 ----
    vllm_realtime_stt_audio_sample_rate: int = field(
        default=16000,
        metadata=_meta(
            help="PCM sample rate; current vLLM Realtime requires 16000.",
            hot=False, apply="restart",
            ui_hints={"widget": "number", "advanced": True},
            min=8000, max=48000,
        ),
    )
    vllm_realtime_stt_connect_timeout: float = field(
        default=10.0,
        metadata=_meta(
            help="WebSocket connection and session-setup timeout in seconds.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
            min=1.0, max=120.0,
        ),
    )
    vllm_realtime_stt_final_timeout: float = field(
        default=60.0,
        metadata=_meta(
            help="Maximum wait for transcription.done after the final commit in seconds.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
            min=1.0, max=600.0,
        ),
    )
