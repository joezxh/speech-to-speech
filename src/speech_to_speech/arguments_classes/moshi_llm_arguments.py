"""Moshi 本地音频原生 LLM backend arguments.

Moshi 是 Kyutai 开源的 audio-native LLM —— 直接吃波形音频当输入、直接出波形音频当输出，
不需要 STT/TTS 中转。config_prefix="moshi_llm" 所以字段名都带 ``moshi_llm_`` 前缀，
``normalize_config`` 会自动去掉前缀变成 handler kwargs。

继承 LanguageModelBaseArguments —— Persona + Agent 字段（persona_role / persona_template /
default_tools 等）自动继承，handler 可以直接消费。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from speech_to_speech.arguments_classes.language_model_base_arguments import (
    LanguageModelBaseArguments,
)


def _meta(**overrides):
    """Metadata 辅助：合并 help + 默认字段。"""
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
class MoshiHandlerArguments(LanguageModelBaseArguments):
    """Moshi 本地音频原生 LLM 后端配置。

    config_prefix="moshi_llm" —— 以下 ``moshi_llm_*`` 字段会被 normalize
    去掉前缀传给 handler.setup()。

    注意：本类仅声明 Moshi 专属字段。基类 LanguageModelBaseArguments 的
    ``model_name``、Persona 字段、Agent 字段等由上游的 dataclass 继承链提供。
    这里没有显式继承，因为 config_prefix 机制让基类字段自动被包含。
    """

    # ---- 模型加载 ----
    moshi_llm_model_name: str = field(
        default="kyutai/moshikoshi-0.95-fp16",
        metadata=_meta(
            help="Moshi audio LLM HuggingFace repo id 或本地路径。",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    moshi_llm_device: str = field(
        default="auto",
        metadata={
            "help": "Torch device: cuda / cpu / mps / auto。",
            "hot_reloadable": False, "apply_target": "restart", "scope": "per-unit",
            "ui_hints": {"widget": "select", "advanced": True},
            "choices": ["auto", "cuda", "cpu", "mps"],
        },
    )
    moshi_llm_torch_dtype: str = field(
        default="float16",
        metadata={
            "help": "模型精度。auto 自动选最优，bfloat16 / float16 / float32 强制指定。",
            "hot_reloadable": False, "apply_target": "restart", "scope": "per-unit",
            "ui_hints": {"widget": "select", "advanced": True},
            "choices": ["float16", "bfloat16", "float32"],
        },
    )
    moshi_llm_backend: str = field(
        default="auto",
        metadata={
            "help": "Torch audio backend。auto 自动选最优。",
            "hot_reloadable": False, "apply_target": "restart", "scope": "per-unit",
            "ui_hints": {"widget": "select", "advanced": True},
            "choices": ["auto", "torchaudio", "soundfile"],
        },
    )

    # ---- 音频上下文 ----
    moshi_llm_max_audio_length: float = field(
        default=30.0,
        metadata={
            "help": "最大音频上下文（秒）。模型能同时记住的对话时长。",
            "min": 1.0, "max": 120.0,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    moshi_llm_sample_rate: int = field(
        default=24000,
        metadata={
            "help": "输入/输出采样率。Moshi 原生输出 24kHz，也支持 16kHz / 32kHz / 48kHz。",
            "hot_reloadable": False, "apply_target": "restart", "scope": "per-unit",
            "ui_hints": {"widget": "select", "advanced": True},
            "choices": [16000, 24000, 32000, 48000],
        },
    )

    # ---- 推理行为 ----
    moshi_llm_enable_thinking: bool = field(
        default=False,
        metadata=_meta(
            help="启用 thinking tokens 输出（如果模型支持）。",
            hot=True, apply="handler",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )

    # ---- 编译加速 ----
    moshi_llm_compile_mode: str = field(
        default="none",
        metadata={
            "help": "torch.compile 模式。none=不编译，default=默认，reduce-overhead=减少首 token 延迟。",
            "hot_reloadable": False, "apply_target": "restart", "scope": "per-unit",
            "ui_hints": {"widget": "select", "advanced": True},
            "choices": ["none", "default", "reduce-overhead"],
        },
    )
