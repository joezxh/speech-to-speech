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
class Qwen3ASRSTTHandlerArguments(HotwordSupportMixin):
    # ---- 模型/设备切换（必须重启）----
    qwen3_asr_model_name: str = field(
        default="Qwen/Qwen3-ASR-0.6B-hf",
        metadata=_meta(
            help=(
                "The Qwen3-ASR checkpoint to load through Transformers. "
                "'Qwen/Qwen3-ASR-1.7B-hf' is more accurate and needs about 4 GB of VRAM. "
                "Default is 'Qwen/Qwen3-ASR-0.6B-hf'."
            ),
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    qwen3_asr_revision: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Hub branch, tag, or commit for both the Qwen3-ASR processor and weights. Defaults to main.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    qwen3_asr_device: str = field(
        default="auto",
        metadata=_meta(
            help="The device to run on. Options: 'auto' (first available of CUDA, NPU, XPU, MPS, CPU), 'cuda', 'npu', 'xpu', 'mps', 'cpu'. Default is 'auto'.",
            hot=False, apply="restart",
            ui_hints={"widget": "select", "advanced": False},
            choices=("auto", "cuda", "npu", "xpu", "mps", "cpu"),
        ),
    )
    qwen3_asr_torch_dtype: str = field(
        default="auto",
        metadata=_meta(
            help=(
                "The model dtype. 'auto' picks bfloat16 on CUDA, float16 on MPS and float32 on CPU. "
                "Also accepts 'float32', 'float16' or 'bfloat16'. Default is 'auto'."
            ),
            hot=False, apply="restart",
            ui_hints={"widget": "select", "advanced": True},
            choices=("auto", "float32", "float16", "bfloat16"),
        ),
    )

    # ---- 推理/解码参数（热改生效）----
    qwen3_asr_language: str = field(
        default="auto",
        metadata=_meta(
            help=(
                "The language of the speech as an ISO code ('en', 'fr', 'zh', ...) or a name ('English'). "
                "'auto' lets the model identify the language of each final turn and forwards it to the LLM "
                "and TTS. Default is 'auto'."
            ),
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    qwen3_asr_prompt: Optional[str] = field(
        default=None,
        metadata=_meta(
            help=(
                "Optional context or hotwords that bias the transcription, "
                "for example 'Vocabulary: Quilter, apostle.'. Default is None."
            ),
            hot=True, apply="handler",
            ui_hints={"widget": "textarea", "advanced": True},
        ),
    )
    qwen3_asr_gen_max_new_tokens: int = field(
        default=256,
        metadata=_meta(
            help="The maximum number of tokens to generate per turn. Default is 256.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
            min=1, max=4096,
        ),
    )
    # Beam search 生成参数：>1 时对每次转写启用 beam search，可在同音/近音词之间
    # 择优，提升转写准确率；代价是解码延迟与显存占用随 beam 数近似线性增长，
    # 实时语音场景请谨慎调高。默认 1 = 不启用 beam，与不设置时的行为完全一致。
    qwen3_asr_gen_num_beams: int = field(
        default=1,
        metadata=_meta(
            help=(
                "Number of beams for beam search decoding (>1 enables it). "
                "Higher values can disambiguate homophones and improve accuracy, "
                "but increase latency roughly linearly. Default is 1 (no beam search)."
            ),
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": False},
            min=1, max=16,
        ),
    )
