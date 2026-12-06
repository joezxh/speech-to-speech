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
class OrukeetSTTHandlerArguments(HotwordSupportMixin):
    # ---- 模型/设备切换（必须重启）----
    orukeet_model_name: str = field(
        default="oruk/orukeet",
        metadata=_meta(
            help="The Orukeet NeMo ASR repository. Default is 'oruk/orukeet'.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    orukeet_checkpoint_filename: str = field(
        default="orukeet-v0.1.0.nemo",
        metadata=_meta(
            help="The NeMo checkpoint filename in the repository. Default is 'orukeet-v0.1.0.nemo'.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    orukeet_checkpoint_revision: str = field(
        default="555136b50265a132d4cea0d35560c26fc4f657ab",
        metadata=_meta(
            help="The Hugging Face revision that contains the NeMo checkpoint. Default is '555136b50265a132d4cea0d35560c26fc4f657ab'.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    orukeet_device: str = field(
        default="auto",
        metadata=_meta(
            help="The device to run on. Options: 'auto' (CUDA, then NPU, then CPU), 'cuda', 'npu', 'cpu'. Default is 'auto'.",
            hot=False, apply="restart",
            ui_hints={"widget": "select", "advanced": False},
            choices=("auto", "cuda", "npu", "cpu"),
        ),
    )

    # ---- 解码参数（热改生效）----
    orukeet_language: str = field(
        default="auto",
        metadata=_meta(
            help="Fallback language code when text language detection does not return a code. Default is 'auto' (reports 'en' until the first detection).",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
