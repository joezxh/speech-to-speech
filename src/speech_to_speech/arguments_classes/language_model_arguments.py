"""本地推理 LLM backend arguments — Transformers / MLX / Zerogpu。

P0 策略：本地模型 device / dtype / quantization / is_vlm 全部要重启；
         temperature / max_new_tokens / do_sample 等推理参数全部可热改。
"""

from dataclasses import dataclass, field

from speech_to_speech.arguments_classes.language_model_base_arguments import LanguageModelBaseArguments

MLX_DEFAULT_LM_MODEL = "mlx-community/Qwen3.5-4B-4bit"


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
class LanguageModelHandlerArguments(LanguageModelBaseArguments):
    """Transformers 后端基类；Zerogpu 和 MLX 从它派生。"""

    # ---- 模型加载（必须重启）----
    llm_device: str = field(
        default="auto",
        metadata=_meta(help="Device: auto / cuda / cpu / xpu / npu / mps. 'auto' picks GPU then CPU.",
                        hot=False, apply="restart", ui_hints={"widget": "select", "advanced": False}),
    )
    llm_torch_dtype: str = field(
        default="float16",
        metadata={
            "choices": ("float32", "float16", "bfloat16"),
            "help": "PyTorch dtype. float16/bfloat16 recommended.",
            "hot_reloadable": False, "apply_target": "restart",
            "ui_hints": {"widget": "select", "advanced": True},
        },
    )
    llm_load_in_8bit: bool = field(
        default=False,
        metadata=_meta(help="Load with bitsandbytes 8-bit quantization.",
                        hot=False, apply="restart", ui_hints={"widget": "switch", "advanced": True}),
    )
    llm_load_in_4bit: bool = field(
        default=False,
        metadata=_meta(help="Load with bitsandbytes 4-bit (NF4). Overrides 8-bit.",
                        hot=False, apply="restart", ui_hints={"widget": "switch", "advanced": True}),
    )
    llm_is_vlm: bool = field(
        default=False,
        metadata=_meta(help="Vision Language Model — loads AutoProcessor + AutoModelForImageTextToText.",
                        hot=False, apply="restart", ui_hints={"widget": "switch", "advanced": True}),
    )

    # ---- 推理参数（均可热改）----
    llm_gen_max_new_tokens: int = field(
        default=1024,
        metadata={
            "help": "Max new tokens per completion.",
            "min": 1, "max": 8192,
            "hot_reloadable": True, "apply_target": "handler",
            "ui_hints": {"widget": "number", "advanced": False},
        },
    )
    llm_gen_min_new_tokens: int = field(
        default=0,
        metadata={
            "help": "Min new tokens per completion.",
            "min": 0, "max": 4096,
            "hot_reloadable": True, "apply_target": "handler",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    llm_gen_temperature: float = field(
        default=0.0,
        metadata={
            "help": "Sampling temperature. 0.0 = deterministic.",
            "min": 0.0, "max": 2.0,
            "hot_reloadable": True, "apply_target": "handler",
            "ui_hints": {"widget": "slider", "advanced": False},
        },
    )
    llm_gen_do_sample: bool = field(
        default=False,
        metadata=_meta(help="Enable sampling. False = greedy.",
                        hot=True, apply="handler", ui_hints={"widget": "switch", "advanced": True}),
    )


@dataclass
class MLXLanguageModelHandlerArguments(LanguageModelHandlerArguments):
    """Apple Silicon MLX backend — 覆盖 model_name 默认值和 device 默认值。"""

    model_name: str = field(
        default=MLX_DEFAULT_LM_MODEL,
        metadata=_meta(help="MLX language model ID. Default 4-bit Qwen3.5-4B.",
                        hot=False, apply="restart", ui_hints={"widget": "input", "advanced": False}),
    )
    llm_device: str = field(
        default="mps",
        metadata=_meta(help="MLX device. Default 'mps' on Apple Silicon.",
                        hot=False, apply="restart", ui_hints={"widget": "select", "advanced": False}),
    )
