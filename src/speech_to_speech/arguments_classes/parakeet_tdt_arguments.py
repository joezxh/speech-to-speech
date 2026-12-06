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
class ParakeetTDTSTTHandlerArguments(HotwordSupportMixin):
    """
    Arguments for the Parakeet TDT Speech-to-Text handler.

    Parakeet TDT 0.6B v3 is a 600M parameter multilingual ASR model from NVIDIA.
    - On MPS (Apple Silicon): Uses mlx-audio with mlx-community/parakeet-tdt-0.6b-v3
    - On CUDA/CPU: Uses nano-parakeet (pure PyTorch) with nvidia/parakeet-tdt-0.6b-v3
    """

    # ---- 模型/设备切换（必须重启）----
    parakeet_tdt_model_name: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="The Parakeet TDT model to use. Defaults to 'mlx-community/parakeet-tdt-0.6b-v3' for MPS or 'nvidia/parakeet-tdt-0.6b-v3' for CUDA/CPU.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    parakeet_tdt_device: str = field(
        default="auto",
        metadata=_meta(
            help="Device to run the model on. 'auto' will use MPS on macOS, otherwise CUDA, then NPU, then CPU. Options: 'auto', 'cuda', 'npu', 'mps', 'cpu'. Default is 'auto'.",
            hot=False, apply="restart",
            ui_hints={"widget": "select", "advanced": False},
            choices=("auto", "cuda", "npu", "mps", "cpu"),
        ),
    )

    # ---- 解码参数（热改生效）----
    parakeet_tdt_language: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Accepted for compatibility with existing commands. Parakeet decoders always select the language automatically; this value does not constrain transcription or replace detected language metadata. Use 'auto' or leave unset for automatic language detection.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
