from dataclasses import dataclass, field
from typing import Optional

from speech_to_speech.arguments_classes.hotword_support import PronunciationSupportMixin


def _meta(**overrides):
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
class OpenAICompatibleTTSHandlerArguments(PronunciationSupportMixin):
    """Connection and audio settings for an OpenAI-compatible TTS server."""

    openai_tts_base_url: str = field(
        default="http://localhost:8091/v1",
        metadata=_meta(
            help="Base URL of the OpenAI-compatible server, including /v1.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    openai_tts_api_key: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Optional bearer token. If unset, OPENAI_API_KEY is used when available.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    openai_tts_model: str = field(
        default="Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice",
        metadata=_meta(
            help="Model identifier sent to POST /audio/speech.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    openai_tts_voice: str = field(
        default="aiden",
        metadata=_meta(
            help="Voice name sent with speech requests.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    openai_tts_voice_override: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="If set, always send this voice to the TTS server and ignore voices requested by realtime clients. "
            "Use when the server's voice names differ from the client's (e.g. a non-Qwen TTS engine).",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    openai_tts_language: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Optional fixed language value forwarded unchanged with every speech request.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    openai_tts_task_type: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Optional vLLM-Omni task type such as CustomVoice, VoiceDesign, or Base.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    openai_tts_instructions: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Optional voice style instructions for compatible servers.",
            hot=True, apply="handler",
            ui_hints={"widget": "textarea", "advanced": True},
        ),
    )
    openai_tts_response_format: str = field(
        default="pcm",
        metadata=_meta(
            help="Audio response format. The adapter currently supports pcm and wav.",
            hot=True, apply="handler",
            choices=("pcm", "wav"),
            ui_hints={"widget": "select", "advanced": True},
        ),
    )
    openai_tts_sample_rate: int = field(
        default=24000,
        metadata=_meta(
            help="Sample rate of raw PCM returned by the server. Qwen3-TTS uses 24000.",
            hot=False, apply="restart",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
    openai_tts_speed: float = field(
        default=1.0,
        metadata=_meta(
            help="Speech speed for compatible non-streaming endpoints.",
            hot=True, apply="handler",
            ui_hints={"widget": "slider", "advanced": False},
        ),
    )
    openai_tts_stream: bool = field(
        default=False,
        metadata=_meta(
            help="Opt in to the vLLM-Omni stream=true extension.",
            hot=False, apply="restart",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    openai_tts_timeout: float = field(
        default=300.0,
        metadata=_meta(
            help="HTTP request timeout in seconds.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
    openai_tts_blocksize: int = field(
        default=512,
        metadata=_meta(
            help="Pipeline output chunk size in 16 kHz samples.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
