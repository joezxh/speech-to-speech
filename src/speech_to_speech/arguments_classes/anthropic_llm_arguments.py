"""Anthropic LLM backend arguments（通过 OpenAI 兼容端点接入）.

config_prefix="anthropic_llm" 所以字段名都带 ``anthropic_llm_`` 前缀，
``normalize_config`` 会自动去掉前缀变成 handler kwargs。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from speech_to_speech.arguments_classes.chat_completions_language_model_arguments import (
    ChatCompletionsLanguageModelHandlerArguments,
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
class AnthropicLLMHandlerArguments(ChatCompletionsLanguageModelHandlerArguments):
    """Anthropic LLM 后端配置（通过 Anthropic 的 OpenAI 兼容端点接入）。

    注意：Anthropic OpenAI 兼容端点只支持 /chat/completions，不支持 /responses。
    """

    # ---- 远程连接 ----
    anthropic_llm_model_name: str = field(
        default="claude-sonnet-4-20250514",
        metadata=_meta(
            help="Anthropic 模型名。例如 claude-sonnet-4-20250514 / claude-3-5-haiku-latest / claude-opus-4。",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    anthropic_llm_api_key: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Anthropic API key。留空则从 ANTHROPIC_API_KEY 环境变量读取。",
            hot=True, apply="handler",
            ui_hints={"widget": "password", "advanced": False},
        ),
    )
    anthropic_llm_stream: bool = field(
        default=True,
        metadata=_meta(
            help="是否启用流式响应。",
            hot=True, apply="handler",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    anthropic_llm_request_timeout_s: float = field(
        default=60.0,
        metadata={
            "help": "单请求超时秒数。Anthropic 官方推荐 60+ 以应对复杂推理请求。",
            "min": 1.0, "max": 300.0,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
