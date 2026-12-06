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
class OpenAIRealtimeSTTHandlerArguments(HotwordSupportMixin):
    """Connection settings for an OpenAI Realtime transcription session."""

    # ---- 远程连接（热改重建 client 即可）----
    openai_realtime_stt_base_url: str = field(
        default="wss://api.openai.com/v1",
        metadata=_meta(
            help="Base URL for the OpenAI Realtime API, including /v1.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    openai_realtime_stt_api_key: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Optional bearer token. OPENAI_API_KEY is used for the official endpoint when unset.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    openai_realtime_stt_model: str = field(
        default="gpt-live-transcribe",
        metadata=_meta(
            help="Realtime transcription model identifier.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )

    # ---- 会话/音频参数 ----
    openai_realtime_stt_language: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Optional language hint for the transcription session.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    openai_realtime_stt_audio_sample_rate: int = field(
        default=24000,
        metadata=_meta(
            help="PCM sample rate; hosted OpenAI Realtime requires 24000.",
            hot=False, apply="restart",
            ui_hints={"widget": "number", "advanced": True},
            min=8000, max=48000,
        ),
    )
    openai_realtime_stt_connect_timeout: float = field(
        default=10.0,
        metadata=_meta(
            help="WebSocket connection and session-setup timeout in seconds.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
            min=1.0, max=120.0,
        ),
    )
    openai_realtime_stt_final_timeout: float = field(
        default=60.0,
        metadata=_meta(
            help="Maximum wait for the committed final transcript in seconds.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
            min=1.0, max=600.0,
        ),
    )
