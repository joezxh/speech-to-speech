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
class WhisperSTTHandlerArguments(HotwordSupportMixin):
    # ---- 模型/设备切换（必须重启）----
    stt_model_name: str = field(
        default="distil-whisper/distil-large-v3",
        metadata=_meta(
            help="The pretrained Whisper model to use. Default is 'distil-whisper/distil-large-v3'.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    stt_device: str = field(
        default="cuda",
        metadata=_meta(
            help="The device type on which the model will run: 'auto' (first available of CUDA, NPU, XPU, MPS, CPU), 'cuda', 'npu', 'xpu', 'mps', or 'cpu'. Default is 'cuda'.",
            hot=False, apply="restart",
            ui_hints={"widget": "select", "advanced": False},
            choices=("auto", "cuda", "npu", "xpu", "mps", "cpu"),
        ),
    )
    stt_torch_dtype: str = field(
        default="float16",
        metadata=_meta(
            help="The PyTorch data type for the model and input tensors. One of `float32` (full-precision), `float16` or `bfloat16` (both half-precision).",
            hot=False, apply="restart",
            ui_hints={"widget": "select", "advanced": True},
            choices=("float32", "float16", "bfloat16"),
        ),
    )
    stt_compile_mode: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Compile mode for torch compile. Either 'default', 'reduce-overhead' and 'max-autotune'. Default is None (no compilation)",
            hot=False, apply="restart",
            ui_hints={"widget": "select", "advanced": True},
            choices=("default", "reduce-overhead", "max-autotune"),
        ),
    )

    # ---- 推理/解码参数（热改生效）----
    stt_gen_max_new_tokens: int = field(
        default=128,
        metadata=_meta(
            help="The maximum number of new tokens to generate. Default is 128.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
            min=1, max=4096,
        ),
    )
    stt_gen_num_beams: int = field(
        default=1,
        metadata=_meta(
            help="The number of beams for beam search. Default is 1, implying greedy decoding.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": False},
            min=1, max=16,
        ),
    )
    stt_gen_return_timestamps: bool = field(
        default=False,
        metadata=_meta(
            help="Whether to return timestamps with transcriptions. Default is False.",
            hot=True, apply="handler",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    stt_gen_task: str = field(
        default="transcribe",
        metadata=_meta(
            help="The task to perform, typically 'transcribe' for transcription. Default is 'transcribe'.",
            hot=True, apply="handler",
            ui_hints={"widget": "select", "advanced": True},
            choices=("transcribe", "translate"),
        ),
    )
    stt_language: Optional[str] = field(
        default="en",
        metadata=_meta(
            help="The language for the conversation. Choose between 'en' (english), 'fr' (french), 'es' (spanish), 'zh' (chinese), 'ko' (korean), 'ja' (japanese), 'hi' (hindi) or 'None'. If using 'auto', the language is automatically detected and can change during the conversation. Default is 'en'.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
