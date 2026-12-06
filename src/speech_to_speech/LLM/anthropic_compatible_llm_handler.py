"""Anthropic OpenAI-compatible LLM handler.

继承 BaseOpenAICompatibleHandler，仅补：
  - 默认 base_url（当 config 没显式传时）
  - 默认 api_key（从 ANTHROPIC_API_KEY env 兜底）
"""

from __future__ import annotations

import os

from speech_to_speech.LLM.base_openai_compatible_language_model import (
    BaseOpenAICompatibleHandler,
)

ANTHROPIC_BASE_URL = "https://api.anthropic.com/v1"


class AnthropicLLMHandler(BaseOpenAICompatibleHandler):
    """Anthropic 通过 OpenAI 兼容端点接入的 LLM handler.

    注意：Anthropic 的 OpenAI 兼容端点只支持 /chat/completions，不支持 /responses。
    本 handler 继承 BaseOpenAICompatibleHandler 走 chat-completions 路径。
    """

    provider_backend: str = "anthropic-openai-compat"

    def __init__(self, stop_event, queue_in, queue_out, setup_args=(), setup_kwargs=None):
        setup_kwargs = dict(setup_kwargs or {})
        if not setup_kwargs.get("base_url"):
            setup_kwargs["base_url"] = ANTHROPIC_BASE_URL
        if not setup_kwargs.get("api_key"):
            setup_kwargs["api_key"] = os.getenv("ANTHROPIC_API_KEY")
        super().__init__(stop_event, queue_in, queue_out, setup_args, setup_kwargs)
