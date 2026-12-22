"""DashScope OpenAI-compatible LLM handler.

继承 BaseOpenAICompatibleHandler，仅补：
  - 默认 base_url（当 config 没显式传时）
  - 默认 api_key（从 DASHSCOPE_API_KEY env 兜底）
"""

from __future__ import annotations

import os

from speech_to_speech.LLM.base_openai_compatible_language_model import (
    BaseOpenAICompatibleHandler,
)
from speech_to_speech.unified_settings import get_settings

DASHSCOPE_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"


class DashScopeLLMHandler(BaseOpenAICompatibleHandler):
    """DashScope 兼容 OpenAI chat-completions 端点的 LLM handler."""

    provider_backend: str = "dashscope-openai-compat"

    def __init__(self, stop_event, queue_in, queue_out, setup_args=(), setup_kwargs=None):
        setup_kwargs = dict(setup_kwargs or {})
        if not setup_kwargs.get("base_url"):
            setup_kwargs["base_url"] = DASHSCOPE_BASE_URL
        if not setup_kwargs.get("api_key"):
            setup_kwargs["api_key"] = get_settings().get_str("integrations.providers.dashscope_api_key")
        super().__init__(stop_event, queue_in, queue_out, setup_args, setup_kwargs)
