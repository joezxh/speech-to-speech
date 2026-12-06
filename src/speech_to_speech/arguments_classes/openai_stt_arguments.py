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
class OpenAICompatibleSTTHandlerArguments(HotwordSupportMixin):
    """Connection settings for an OpenAI-compatible STT server."""

    # ---- 远程连接（热改重建 client 即可）----
    openai_stt_base_url: str = field(
        default="http://localhost:8000/v1",
        metadata=_meta(
            help="Base URL of the OpenAI-compatible server, including /v1.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    openai_stt_api_key: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Optional bearer token. For https://api.openai.com/v1 only, OPENAI_API_KEY is used when this flag is unset.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    openai_stt_model: Optional[str] = field(
        default="nvidia/parakeet-tdt-0.6b-v3",
        metadata=_meta(
            help="Optional model identifier sent to POST /audio/transcriptions. May be omitted when the server selects a model from the language.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )

    # ---- 请求参数（热改生效）----
    openai_stt_language: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Optional ISO language hint sent with each transcription request.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    openai_stt_response_format: str = field(
        default="json",
        metadata=_meta(
            help="Transcription response format. The adapter supports json and text.",
            hot=True, apply="handler",
            ui_hints={"widget": "select", "advanced": True},
            choices=("json", "text"),
        ),
    )
    openai_stt_timeout: float = field(
        default=60.0,
        metadata=_meta(
            help="HTTP request timeout in seconds.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
            min=1.0, max=600.0,
        ),
    )
    openai_stt_max_window_s: Optional[float] = field(
        default=None,
        metadata=_meta(
            help="Maximum audio duration per HTTP upload (seconds, at least 1). Unset preserves whole-turn uploads.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
            min=1.0, max=600.0,
        ),
    )
    openai_stt_profile: str = field(
        default="transcription",
        metadata=_meta(
            help="transcription uses the Audio API; nemotron uses native vLLM audio chat with annotations.",
            hot=True, apply="handler",
            ui_hints={"widget": "select", "advanced": True},
            choices=("transcription", "nemotron"),
        ),
    )
    openai_stt_instruction: str = field(
        default="",
        metadata=_meta(
            help="Optional transcription instruction for the nemotron profile, replacing the default plain-transcription one. Recognition context, terms and the language hint are still appended.",
            hot=True, apply="handler",
            ui_hints={"widget": "textarea", "advanced": True},
        ),
    )
    openai_stt_recognition_context: str = field(
        default="",
        metadata=_meta(
            help="Optional recognition context for the nemotron profile; not assistant instructions.",
            hot=True, apply="handler",
            ui_hints={"widget": "textarea", "advanced": True},
        ),
    )
    openai_stt_context_terms: list[str] = field(
        default_factory=list,
        metadata=_meta(
            help="Optional vocabulary spellings for the nemotron profile, listed once in the prompt.",
            hot=True, apply="handler",
            ui_hints={"widget": "textarea", "advanced": True},
        ),
    )
    openai_stt_drop_filler_only: bool = field(
        default=False,
        metadata=_meta(
            help="For the nemotron profile, treat a transcript that is only a short interjection (Uh-huh, Uh-oh, Oh) or sound label (Cough, Laughter) as empty. Also drops those when really said.",
            hot=True, apply="handler",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    openai_stt_max_output_tokens: int = field(
        default=384,
        metadata=_meta(
            help="Output token budget for the nemotron profile. Truncated transcripts fail the request.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
            min=1, max=8192,
        ),
    )
