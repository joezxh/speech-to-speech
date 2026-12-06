"""Audio LLM backend arguments — OpenAI-compatible 全双工 Audio LLM。

config_prefix="audio_llm" 所以字段名都带 ``audio_llm_`` 前缀，
``normalize_config`` 会自动去掉前缀变成 handler kwargs。

走 OpenAI **audio-compatible** 端点（类似 gpt-4o-audio / Gemini Audio / DashScope AudioLLM），
支持音频输入 + 音频输出的全双工交互。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Optional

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
class AudioLLMArguments(LanguageModelBaseArguments):
    """云端 OpenAI-compatible Audio LLM 后端配置（全双工音频输入/输出）。

    继承 LanguageModelBaseArguments 的 persona_role / persona_style / persona_template /
    default_tools / tool_auto_detect / max_tool_rounds / chat_size / compact_history 等。

    config_prefix="audio_llm" —— 以下 ``audio_llm_*`` 字段会被 normalize
    去掉前缀传给 handler.setup()。
    """

    # ---- 模型标识（需重启）----
    audio_llm_model_name: str = field(
        default="gpt-4o-audio",
        metadata=_meta(
            help="Audio LLM 模型名。热门选择：gpt-4o-audio / audio-plus / qwen-audio-turbo。",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )

    # ---- 远程连接（均可热改：handler 重建 client 即可）----
    audio_llm_api_key: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Audio LLM API key。留空则从 AUDIO_LLM_API_KEY 环境变量读取。",
            hot=True, apply="handler",
            ui_hints={"widget": "password", "advanced": False},
        ),
    )
    audio_llm_base_url: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Audio LLM 兼容端点 base URL。None 则使用 OpenAI 默认。",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    audio_llm_protocol: Literal["openai-audio", "openai-chat-ext"] = field(
        default="openai-audio",
        metadata={
            "choices": ("openai-audio", "openai-chat-ext"),
            "help": "协议类型：openai-audio = /audio/chat 端点；openai-chat-ext = /chat/completions 扩展端点。",
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "select", "advanced": True},
        },
    )
    audio_llm_sample_rate: int = field(
        default=16000,
        metadata={
            "help": "输入音频采样率（Hz）。16000 / 24000 / 48000。",
            "min": 8000, "max": 96000,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    audio_llm_stream: bool = field(
        default=True,
        metadata=_meta(
            help="是否启用流式响应。",
            hot=False, apply="restart",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    audio_llm_audio_in: bool = field(
        default=True,
        metadata=_meta(
            help="启用音频输入（直接把用户音频发给 LLM）。",
            hot=True, apply="handler",
            ui_hints={"widget": "switch", "advanced": False},
        ),
    )
    audio_llm_audio_out: bool = field(
        default=True,
        metadata=_meta(
            help="启用音频输出（请求 LLM 返回音频）。",
            hot=True, apply="handler",
            ui_hints={"widget": "switch", "advanced": False},
        ),
    )
