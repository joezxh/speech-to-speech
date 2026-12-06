from dataclasses import dataclass, field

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
class SupertonicTTSHandlerArguments(PronunciationSupportMixin):
    supertonic_tts_voice: str = field(
        default="M1",
        metadata=_meta(
            help="Voice style for Supertonic TTS (M1-M5 or F1-F5). Default is M1.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    supertonic_tts_lang: str = field(
        default="na",
        metadata=_meta(
            help="Language code for Supertonic TTS (default: 'na' for auto/language-agnostic).",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    supertonic_tts_speed: float = field(
        default=1.0,
        metadata=_meta(
            help="Speed modifier for Supertonic TTS (0.7 to 2.0). Default is 1.0.",
            hot=True, apply="handler",
            min=0.7, max=2.0,
            ui_hints={"widget": "slider", "advanced": False},
        ),
    )
    supertonic_tts_blocksize: int = field(
        default=512,
        metadata=_meta(
            help="Audio chunk size in samples for streaming output. Default is 512.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
