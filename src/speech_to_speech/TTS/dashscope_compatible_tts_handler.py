"""DashScope OpenAI-compatible TTS handler.

继承 OpenAICompatibleTTSHandler，仅覆盖 ``__init__`` 补默认值：
  - 默认 base_url 指向 DashScope 兼容端点
  - api_key 从 DASHSCOPE_API_KEY 环境变量兜底

DashScope 兼容 OpenAI /v1/audio/speech 协议，arguments 字段名
``dashscope_tts_*`` 去掉前缀后直接匹配基类 setup() 参数，
因此不需要额外字段映射。
"""

from __future__ import annotations

import os

from speech_to_speech.TTS.openai_compatible_handler import OpenAICompatibleTTSHandler
from speech_to_speech.unified_settings import get_settings

DASHSCOPE_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"


class DashScopeTTSHandler(OpenAICompatibleTTSHandler):
    """DashScope 兼容 OpenAI TTS 端点的 handler."""

    provider_backend = "dashscope-openai-compat"

    def __init__(self, stop_event, queue_in, queue_out, setup_args=(), setup_kwargs=None):
        setup_kwargs = dict(setup_kwargs or {})
        if not setup_kwargs.get("base_url"):
            setup_kwargs["base_url"] = DASHSCOPE_BASE_URL
        if not setup_kwargs.get("api_key"):
            setup_kwargs["api_key"] = get_settings().get_str("integrations.providers.dashscope_api_key")
        super().__init__(stop_event, queue_in, queue_out, setup_args, setup_kwargs)
