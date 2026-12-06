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
class MiniMaxTTSHandlerArguments(PronunciationSupportMixin):
    minimax_tts_api_key: Optional[str] = field(
        default=None,
        metadata=_meta(
            help=("MiniMax API key for TTS. Defaults to the MINIMAX_API_KEY environment variable."),
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    minimax_tts_base_url: str = field(
        default="https://api.minimax.io",
        metadata=_meta(
            help=(
                "Base URL for the MiniMax API. "
                "Use 'https://api.minimaxi.com' for the mainland China endpoint. "
                "Default is 'https://api.minimax.io'."
            ),
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    minimax_tts_model: str = field(
        default="speech-2.8-hd",
        metadata=_meta(
            help=(
                "MiniMax TTS model to use. "
                "Options: 'speech-2.8-hd' (default), "
                "'speech-2.8-turbo' (faster). "
                "Default is 'speech-2.8-hd'."
            ),
            hot=False, apply="restart",
            choices=("speech-2.8-hd", "speech-2.8-turbo"),
            ui_hints={"widget": "select", "advanced": False},
        ),
    )
    minimax_tts_voice: str = field(
        default="English_Graceful_Lady",
        metadata=_meta(
            help=("MiniMax system or custom voice ID. Default is 'English_Graceful_Lady'."),
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    minimax_tts_speed: float = field(
        default=1.0,
        metadata=_meta(
            help="Speech speed for MiniMax TTS. Range: [0.5, 2.0]. Default is 1.0.",
            hot=True, apply="handler",
            min=0.5, max=2.0,
            ui_hints={"widget": "slider", "advanced": False},
        ),
    )
    minimax_tts_vol: float = field(
        default=1.0,
        metadata=_meta(
            help="Volume for MiniMax TTS. Range: (0, 10]. Default is 1.0.",
            hot=True, apply="handler",
            min=0.1, max=10.0,
            ui_hints={"widget": "slider", "advanced": False},
        ),
    )
    minimax_tts_pitch: int = field(
        default=0,
        metadata=_meta(
            help="Pitch adjustment for MiniMax TTS. Range: [-12, 12]. Default is 0.",
            hot=True, apply="handler",
            min=-12, max=12,
            ui_hints={"widget": "number", "advanced": False},
        ),
    )
    minimax_tts_blocksize: int = field(
        default=512,
        metadata=_meta(
            help=("Pipeline audio chunk size in samples. Default is 512."),
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )

    minimax_tts_timeout: float = field(
        default=30.0,
        metadata=_meta(
            help="Total timeout in seconds for one MiniMax synthesis request. Must be > 0.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
