"""旧版 SenseVoice arguments（prefix=sensevoice_stt，未在 backend_registry 注册）。

保留以便兼容旧配置；新版已改为 sense_voice_stt_arguments.py（prefix=sense_voice_stt）。
"""

from dataclasses import dataclass, field

from speech_to_speech.arguments_classes.hotword_support import HotwordSupportMixin


def _meta(**overrides):
    defaults = {
        "help": "", "hot_reloadable": False, "apply_target": "restart",
        "scope": "per-unit", "ui_hints": {"widget": "input", "advanced": False},
    }
    defaults.update(overrides)
    if "hot" in overrides: defaults["hot_reloadable"] = overrides["hot"]
    if "apply" in overrides: defaults["apply_target"] = overrides["apply"]
    return defaults


@dataclass
class SenseVoiceSTTHandlerArguments(HotwordSupportMixin):
    """⚠️ 旧版前缀 sensevoice_stt；backend_registry 实际注册的是 sense_voice_stt。
    本类保留仅为向后兼容，新配置请用 sense_voice_stt_arguments.py。
    """

    sensevoice_stt_model_name: str = field(
        default="SenseVoiceSmall",
        metadata=_meta(help="SenseVoice model name passed to FunASR AutoModel.",
                        hot=False, apply="restart", ui_hints={"widget": "input", "advanced": False}),
    )
    sensevoice_stt_device: str = field(
        default="cuda",
        metadata={
            "choices": ("auto", "cuda", "cpu", "xpu", "npu"),
            "help": "Device for SenseVoice.",
            "hot_reloadable": False, "apply_target": "restart",
            "ui_hints": {"widget": "select", "advanced": False},
        },
    )
    sensevoice_stt_language: str = field(
        default="auto",
        metadata={
            "choices": ("auto", "zh", "en", "yue", "ja", "ko"),
            "help": "Language hint for SenseVoice. 'auto' detects among zh/en/yue/ja/ko.",
            "hot_reloadable": True, "apply_target": "handler",
            "ui_hints": {"widget": "select", "advanced": False},
        },
    )
    sensevoice_stt_use_itn: bool = field(
        default=True,
        metadata=_meta(help="Inverse text normalization (numbers/dates → spoken form).",
                        hot=True, apply="handler", ui_hints={"widget": "switch", "advanced": True}),
    )
