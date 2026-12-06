from dataclasses import dataclass, field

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
class ParakeetUnifiedSTTHandlerArguments(HotwordSupportMixin):
    # ---- 模型/设备切换（必须重启）----
    parakeet_unified_model_name: str = field(
        default="nvidia/parakeet-unified-en-0.6b",
        metadata=_meta(
            help="The NeMo Parakeet Unified ASR checkpoint. Default is 'nvidia/parakeet-unified-en-0.6b'.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    parakeet_unified_device: str = field(
        default="auto",
        metadata=_meta(
            help="The device to run on. Options: 'auto' (CUDA, then NPU, then CPU), 'cuda', 'npu', 'cpu'. Default is 'auto'.",
            hot=False, apply="restart",
            ui_hints={"widget": "select", "advanced": False},
            choices=("auto", "cuda", "npu", "cpu"),
        ),
    )

    # ---- 解码参数（热改生效）----
    parakeet_unified_language: str = field(
        default="en",
        metadata=_meta(
            help="The language code reported with each final transcription. Default is 'en'.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
