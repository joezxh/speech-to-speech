"""DashScope LLM backend arguments.

config_prefix="dashscope_llm" 所以字段名都带 ``dashscope_llm_`` 前缀，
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
class DashScopeLLMHandlerArguments(ChatCompletionsLanguageModelHandlerArguments):
    """DashScope LLM 后端配置（通过 OpenAI 兼容端点接入）。

    config_prefix="dashscope_llm" —— 以下 ``dashscope_llm_*`` 字段会被 normalize
    去掉前缀传给 handler.setup()。基类 ResponsesApiLanguageModelHandlerArguments 里
    那些 ``responses_api_*`` 字段会因前缀不匹配而被 setup 的 **_kwargs 安全吞掉。
    """

    # ---- 远程连接 ----
    dashscope_llm_model_name: str = field(
        default="qwen-plus",
        metadata=_meta(
            help="DashScope 模型名。热门选择：qwen-turbo / qwen-plus / qwen-max / qwen-long。",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    dashscope_llm_api_key: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="DashScope API key。留空则从 DASHSCOPE_API_KEY 环境变量读取。",
            hot=True, apply="handler",
            ui_hints={"widget": "password", "advanced": False},
        ),
    )
    dashscope_llm_base_url: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="DashScope 兼容端点 base URL。默认 https://dashscope.aliyuncs.com/compatible-mode/v1",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    dashscope_llm_stream: bool = field(
        default=True,
        metadata=_meta(
            help="是否启用流式响应。",
            hot=True, apply="handler",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    dashscope_llm_request_timeout_s: float = field(
        default=30.0,
        metadata={
            "help": "单请求超时秒数。",
            "min": 1.0, "max": 300.0,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
