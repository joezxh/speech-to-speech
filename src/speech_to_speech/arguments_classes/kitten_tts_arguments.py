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
class KittenTTSHandlerArguments(PronunciationSupportMixin):
    kitten_model_name: str = field(
        default="KittenML/kitten-tts-mini-0.8",
        metadata=_meta(
            help="The KittenTTS ONNX model repository or local repository directory to use. Default is 'KittenML/kitten-tts-mini-0.8'.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    kitten_device: str = field(
        default="cpu",
        metadata=_meta(
            help="KittenTTS runs on CPU.",
            choices=("cpu",),
            hot=False, apply="restart",
            ui_hints={"widget": "select", "advanced": False},
        ),
    )
    kitten_voice: str = field(
        default="Bruno",
        metadata=_meta(
            help="The voice to use for synthesis. Default is 'Bruno'.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
