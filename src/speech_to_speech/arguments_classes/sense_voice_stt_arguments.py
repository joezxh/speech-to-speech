from dataclasses import dataclass, field

from speech_to_speech.arguments_classes.hotword_support import HotwordSupportMixin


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
class SenseVoiceSTTHandlerArguments(HotwordSupportMixin):
    sense_voice_stt_model_name: str = field(
        default="FunAudioLLM/SenseVoiceSmall",
        metadata={
            "help": "HF model ID or local path for SenseVoice. Default 'FunAudioLLM/SenseVoiceSmall'.",
            "hot_reloadable": False, "apply_target": "restart", "scope": "global",
            "ui_hints": {"widget": "input", "advanced": False},
        },
    )
    sense_voice_stt_device: str = field(
        default="cuda",
        metadata={
            "choices": ("auto", "cuda", "cpu", "xpu", "npu"),
            "help": "Device type. Default 'cuda'.",
            "hot_reloadable": False, "apply_target": "restart", "scope": "global",
            "ui_hints": {"widget": "select", "advanced": False},
        },
    )
    sense_voice_stt_language: str = field(
        default="auto",
        metadata={
            "choices": ("auto", "zh", "en", "yue", "ja", "ko"),
            "help": "Decoding language. Default 'auto'.",
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "select", "advanced": False},
        },
    )
