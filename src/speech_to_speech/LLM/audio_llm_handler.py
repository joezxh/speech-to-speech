"""云端 OpenAI-compatible Audio LLM handler（支持音频输入/输出）。

继承 BaseOpenAICompatibleHandler，补：
  - 默认 api_key（从 AUDIO_LLM_API_KEY env 兜底）
  - setup() override 显式接住 Audio LLM 特有字段（protocol / sample_rate / audio_in / audio_out），
    不再让基类 **_kwargs 吞掉

不在此补默认 base_url —— Audio LLM 端点各家差异大，必须显式配置或走 OpenAI 默认。
"""

from __future__ import annotations

import logging
import os
from typing import Literal, Optional

from speech_to_speech.LLM.base_openai_compatible_language_model import (
    BaseOpenAICompatibleHandler,
)
from speech_to_speech.unified_settings import get_settings

log = logging.getLogger(__name__)


class AudioLLMHandler(BaseOpenAICompatibleHandler):
    """走 OpenAI audio-compatible 端点的全双工 LLM。

    基类 BaseOpenAICompatibleHandler 已经完整实现：
    - setup() 参数签名（model/api_key/base_url/stream 等）
    - reconfigure() 重建 client（热更 api_key/base_url 时自动触发）
    - apply_config_update 钩子

    本 handler 在基类基础上显式存储 Audio LLM 特有参数，方便后续构建
    /audio/chat 请求体时消费。
    """

    provider_backend: str = "audio-llm"

    def __init__(self, stop_event, queue_in, queue_out, setup_args=(), setup_kwargs=None):
        setup_kwargs = dict(setup_kwargs or {})
        # api_key 兜底（handler 不补默认 base_url — 必须显式配置）
        if not setup_kwargs.get("api_key"):
            setup_kwargs["api_key"] = get_settings().get_str("integrations.providers.audio_llm_api_key")
        super().__init__(stop_event, queue_in, queue_out, setup_args, setup_kwargs)

    def setup(
        self,
        model_name: str = "gpt-4o-audio",
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        protocol: Literal["openai-audio", "openai-chat-ext"] = "openai-audio",
        sample_rate: int = 16000,
        stream: bool = True,
        audio_in: bool = True,
        audio_out: bool = True,
        **kwargs,
    ) -> None:
        # 显式存储 Audio LLM 特有字段
        self.protocol = protocol
        self.sample_rate = sample_rate
        self.audio_in = audio_in
        self.audio_out = audio_out
        log.info(
            "AudioLLM setup: model=%s protocol=%s sr=%d audio_in=%s audio_out=%s",
            model_name, protocol, sample_rate, audio_in, audio_out,
        )
        # 把基类 setup 能消费的参数转发过去
        super().setup(
            model_name=model_name,
            api_key=api_key,
            base_url=base_url,
            stream=stream,
            **kwargs,
        )
