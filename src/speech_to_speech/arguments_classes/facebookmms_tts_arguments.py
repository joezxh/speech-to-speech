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
class FacebookMMSTTSHandlerArguments(PronunciationSupportMixin):
    facebook_mms_model_name: str | None = field(
        default=None,
        metadata=_meta(
            help="Optional model override. By default, select the Facebook MMS model from --tts_language.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    tts_language: str = field(
        default="en",
        metadata=_meta(
            help="The language code for the TTS model. Default is 'en' for English.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    facebook_mms_device: str = field(
        default="cuda",
        metadata=_meta(
            help="The device to use for the TTS model: 'auto' (first available of CUDA, NPU, XPU, MPS, CPU), 'cuda', 'npu', 'xpu', 'mps', or 'cpu'. Default is 'cuda'.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    facebook_mms_torch_dtype: str = field(
        default="float32",
        metadata=_meta(
            help="The torch data type to use for the TTS model. Default is 'float32'.",
            hot=False, apply="restart",
            choices=("float16", "bfloat16", "float32"),
            ui_hints={"widget": "select", "advanced": True},
        ),
    )
