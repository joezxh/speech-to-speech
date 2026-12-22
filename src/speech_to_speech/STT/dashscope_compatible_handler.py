"""DashScope 兼容模式 STT handler.

继承 OpenAICompatibleSTTHandler，仅覆盖：
  - 默认 base_url 指向 DashScope 兼容端点
DashScope 兼容 OpenAI /v1/audio/transcriptions 协议，因此 setup_kwargs
中的字段名在 normalize_config 去掉 ``dashscope_stt_`` 前缀后已经和
``OpenAICompatibleSTTHandler.setup()`` 的参数名对齐。
"""

from __future__ import annotations

import os
from typing import Mapping

from speech_to_speech.STT.openai_compatible_handler import OpenAICompatibleSTTHandler
from speech_to_speech.unified_settings import get_settings

DASHSCOPE_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"


class DashScopeSTTHandler(OpenAICompatibleSTTHandler):
    """使用 DashScope 兼容 OpenAI audio/transcriptions 端点。"""

    def __init__(self, stop_event, queue_in, queue_out, setup_args=(), setup_kwargs=None):
        # 自动补 base_url / api_key 默认值（当 config 没显式传时）
        setup_kwargs = dict(setup_kwargs or {})
        if not setup_kwargs.get("base_url"):
            setup_kwargs["base_url"] = DASHSCOPE_BASE_URL
        if not setup_kwargs.get("api_key"):
            setup_kwargs["api_key"] = get_settings().get_str("integrations.providers.dashscope_api_key")

        # DashScope 字段 → OpenAICompatibleSTTHandler 标准字段的映射
        # normalize_config(dashscope_stt_*) 已经去掉了前缀，剩下的字段名如下：
        model = setup_kwargs.pop("model_name", setup_kwargs.pop("model", None))
        if model is not None:
            setup_kwargs.setdefault("model", model)

        language = setup_kwargs.pop("language", None)
        # DashScope 里 language="auto" 意味着不传语言提示
        if language is not None and (isinstance(language, str) and language.lower() != "auto"):
            setup_kwargs["language"] = language
        else:
            # auto 或 None：从 kwargs 中移除，让服务端自动检测
            setup_kwargs.pop("language", None)

        timeout = setup_kwargs.pop("request_timeout_s", None)
        if timeout is not None:
            setup_kwargs["timeout"] = timeout

        # hotwords 由 HotwordSupportMixin 注入 → 透传给基类 setup()，基类已做 merge 到 context_terms
        # （不再手动处理，避免和基类重复 / 冲突）

        # instruction 需要特殊处理：基类 profile="transcription" 时 validation 会拒绝 instruction，
        # 所以先 pop 出来，等基类 setup() 完成后补回 self.instruction 用于下游 extra_fields
        pending_instruction = setup_kwargs.pop("instruction", "")

        # DashScope 特有字段，当前基类没有对应参数 → 放到 gen_kwargs 里当 extra_fields 透传
        gen_kwargs = dict(setup_kwargs.pop("gen_kwargs", None) or {})
        for dashscope_field in ("enable_itn", "stream", "sample_rate"):
            value = setup_kwargs.pop(dashscope_field, None)
            if value is not None:
                # 映射成 DashScope 兼容端点认识的字段名
                if dashscope_field == "enable_itn":
                    gen_kwargs["enable_itn"] = value
                elif dashscope_field == "stream":
                    gen_kwargs["stream"] = value
                elif dashscope_field == "sample_rate":
                    gen_kwargs["sample_rate"] = value
        if gen_kwargs:
            setup_kwargs["gen_kwargs"] = gen_kwargs

        # DashScope 始终走 transcription profile（非 nemotron）
        setup_kwargs.setdefault("profile", "transcription")
        # 允许传 instruction — 通过 gen_kwargs 扩展字段
        # 为了不让基类 validation 因 instruction 而报 profile 不匹配错误，需先把 instruction 移出 setup_kwargs，
        # 等基类 setup() 执行完再设置到 self.instruction
        pending_instruction = setup_kwargs.pop("instruction", "")

        super().__init__(stop_event, queue_in, queue_out, setup_args, setup_kwargs)
        # 基类 setup() 完成后补回 instruction，用于下游 prompt / extra_fields
        if pending_instruction:
            self.instruction = pending_instruction
