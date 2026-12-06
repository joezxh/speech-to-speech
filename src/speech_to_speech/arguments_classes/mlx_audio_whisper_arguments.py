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
class MLXAudioWhisperSTTHandlerArguments(HotwordSupportMixin):
    # ---- 模型切换（必须重启）----
    mlx_audio_whisper_model_name: str = field(
        default="mlx-community/whisper-large-v3-turbo",
        metadata=_meta(
            help="The pretrained MLX Audio Whisper model to use. Default is 'mlx-community/whisper-large-v3-turbo'.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )

    # ---- 推理参数（热改生效）----
    mlx_audio_whisper_gen_kwargs: dict = field(
        default_factory=dict,
        metadata=_meta(
            help="Additional generation kwargs to pass to the model. Default is an empty dict.",
            hot=True, apply="handler",
            ui_hints={"widget": "textarea", "advanced": True},
        ),
    )
    language: Optional[str] = field(
        default="en",
        metadata=_meta(
            help="The conversation language, or 'auto' to detect it per utterance. Default is 'en'.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
