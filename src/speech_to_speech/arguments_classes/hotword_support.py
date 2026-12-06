"""跨 backend 可复用的混入基类 — P2 参数增强。

使用方式：让各 backend 的 arguments 类在继承链里包含这些混入（放在
Backend-specific arguments 之前、公共基类之后），字段自动生效。

    @dataclass
    class WhisperSTTHandlerArguments(HotwordSupportMixin, ...现有继承...):
        whisper_stt_model_name: ...

每个混入基类都要提供完整的 P0 metadata（hot_reloadable=True, apply="handler"）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


def _meta(**overrides):
    defaults = {
        "help": "", "hot_reloadable": False, "apply_target": "restart",
        "scope": "per-unit", "ui_hints": {"widget": "input", "advanced": False},
    }
    defaults.update(overrides)
    if "hot" in overrides:
        defaults["hot_reloadable"] = overrides["hot"]
    if "apply" in overrides:
        defaults["apply_target"] = overrides["apply"]
    return defaults


# ── STT 热词 / 指令 ──────────────────────────────────────────────────────────


@dataclass
class HotwordSupportMixin:
    """STT 热词与系统指令 — 各 backend 可选继承。

    消费侧（handler）的映射约定：
      - Whisper 系列：hotwords → initial_prompt + dict 文件；instruction 不支持
      - OpenAI 兼容：hotwords → recognition_context + context_terms；instruction → instruction
      - SenseVoice：  hotwords 拼接到 prompt；instruction 可选 prefix
      - 其他 backend： 各 handler 在 transcribe() 入口自行映射
    """

    hotwords: Optional[list[str] | str] = field(
        default=None,
        metadata={
            "help": (
                "识别热词表。提升特定词的识别准确率。"
                "可传 list[str]，也可传 '.txt' 路径（每行一个词，自动加载）。"
                "热改后下次 transcribe 调用立即生效。"
            ),
            "hot_reloadable": True,
            "apply_target": "handler",
            "scope": "per-unit",
            "category": "stt",
            "sub_category": "hotwords",
            "ui_hints": {"widget": "textarea", "advanced": True},
        },
    )
    instruction: Optional[str] = field(
        default=None,
        metadata={
            "help": (
                "ASR 系统指令/角色描述，例如 '你是一位医疗助手，请准确识别医疗术语'。"
                "仅 OpenAI 兼容、SenseVoice、DashScope 等后端支持。"
                "热改后下次 transcribe 调用立即生效。"
            ),
            "hot_reloadable": True,
            "apply_target": "handler",
            "scope": "per-unit",
            "category": "stt",
            "sub_category": "system-role",
            "ui_hints": {"widget": "textarea", "advanced": True},
        },
    )


# ── TTS 发音词典 / 指令 ────────────────────────────────────────────────────────


@dataclass
class PronunciationSupportMixin:
    """TTS 发音词典与跨 backend 统一指令 — P4 用（提前定义避免重复）。"""

    pronunciation_dict: Optional[dict[str, str] | str] = field(
        default=None,
        metadata={
            "help": (
                "发音词典。传 dict={原词: 拼音/音标} 或 '.json' 文件路径。"
                "后端支持情况：qwen3-tts 自动发音映射、OpenAI-compatible dict。"
            ),
            "hot_reloadable": True,
            "apply_target": "handler",
            "scope": "per-unit",
            "category": "tts",
            "sub_category": "pronunciation",
            "ui_hints": {"widget": "textarea", "advanced": True},
        },
    )
    tts_instruction: Optional[str] = field(
        default=None,
        metadata={
            "help": (
                "TTS 跨 backend 统一指令字段。各 backend 各自映射："
                "qwen3-tts → instruct、OpenAI-compatible → instructions、"
                "其他后端若无原生支持则忽略。"
            ),
            "hot_reloadable": True,
            "apply_target": "handler",
            "scope": "per-unit",
            "category": "tts",
            "sub_category": "instruction",
            "ui_hints": {"widget": "textarea", "advanced": True},
        },
    )
