"""Moshi 本地音频原生 LLM handler.

Kyutai Moshi —— 音频输入 / 音频输出，跳过 STT/TTS 中间层。
这是骨架实现：声明 setup 签名 + teardown，模型加载和推理逻辑在后续迭代中填充。

pip install moshi 安装。
"""

from __future__ import annotations

import logging
from typing import Any, Iterator, Optional

from speech_to_speech.LLM.language_model import (
    BaseLanguageModelHandler,
    StreamContext,
)
from speech_to_speech.pipeline.messages import (
    LLMResponseChunk,
    RealtimeResponseCreateParams,
)
from speech_to_speech.pipeline.turn_latency import active_turn_latency_tracker

log = logging.getLogger(__name__)


class MoshiHandler(BaseLanguageModelHandler):
    """Kyutai Moshi audio-native LLM — 音频输入/音频输出，跳过 STT/TTS。

    setup() 参数名由 ``normalize_dataclass_config`` 去掉 ``moshi_llm_`` 前缀后直接匹配。
    """

    def __init__(self, stop_event, queue_in, queue_out, setup_args=(), setup_kwargs=None):
        setup_kwargs = dict(setup_kwargs or {})
        # 确保基类 BaseLanguageModelHandler.setup() 需要的 model_name 有值
        setup_kwargs.setdefault("model_name", setup_kwargs.get("model_name", "kyutai/moshikoshi-0.95-fp16"))
        super().__init__(stop_event, queue_in, queue_out, setup_args, setup_kwargs)
        self._model = None
        self._sampling_rate: Optional[int] = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def setup(
        self,
        model_name: str = "kyutai/moshikoshi-0.95-fp16",
        device: str = "auto",
        torch_dtype: str = "float16",
        backend: str = "auto",
        max_audio_length: float = 30.0,
        sample_rate: int = 24000,
        enable_thinking: bool = False,
        compile_mode: str = "none",
        # --- 基类 / Persona / Agent 共享字段（透传给基类） ---
        **kwargs: Any,
    ) -> None:
        """Moshi 特有 setup 参数 + 基类共享参数。

        ``**kwargs`` 会被 ``BaseLanguageModelHandler.setup()`` 消费掉共享字段
        （user_role, enable_lang_prompt, compact_history, persona_*, default_tools, ...）。
        """
        self.model_name = model_name
        self.device = device
        self.torch_dtype = torch_dtype
        self.moshi_backend = backend  # 避免覆盖基类 self.backend（transformers/mlx 那种）
        self.max_audio_length = max_audio_length
        self.sample_rate = sample_rate
        self.enable_thinking = enable_thinking
        self.compile_mode = compile_mode
        self._sampling_rate = sample_rate

        # 基类不做模型加载（Moshi 用自己的加载逻辑），但需要它处理 chat/prompt/persona 等共享状态
        kwargs.setdefault("backend", "transformers")  # 基类要求 backend 值，Moshi 不用它做加载
        kwargs.setdefault("enable_thinking", enable_thinking)
        # 不调用 super().setup() —— 基类会触发 _load_model（Moshi 还没实现）
        # 但我们需要手动设置一些基类共享状态
        self.enable_lang_prompt = kwargs.pop("enable_lang_prompt", False)
        self.stream_batch_sentences = max(1, kwargs.pop("stream_batch_sentences", 3))
        self.current_date = kwargs.pop("llm_current_date", False)
        kwargs.pop("llm_timezone", None)  # 暂时不支持

        # 构造 persona 文本（复用基类静态方法）
        persona_role = kwargs.pop("persona_role", None)
        persona_style = kwargs.pop("persona_style", None)
        persona_template = kwargs.pop("persona_template", None)
        self._persona_text = self._build_persona_text(persona_role, persona_style, persona_template)

        log.info(
            "Moshi handler setup: model=%s device=%s dtype=%s sr=%d max_audio=%.1fs compile=%s thinking=%s",
            model_name, device, torch_dtype, sample_rate, max_audio_length, compile_mode, enable_thinking,
        )
        log.debug("Moshi handler extra kwargs consumed: %s", sorted(kwargs.keys()) if kwargs else "(none)")

    def _load_model(
        self,
        model_name: str,
        device: str,
        torch_dtype: str,
        gen_kwargs: dict[str, Any],
        load_in_8bit: bool = False,
        load_in_4bit: bool = False,
    ) -> None:
        """模型加载占位 —— Moshi 模型通过 ``setup()`` 直接管理，不走 transformers/mlx 路径。

        这个方法被基类抽象要求，但 Moshi 不用它。
        """
        log.info("Moshi _load_model called (no-op for audio-native path)")

    def teardown(self) -> None:
        """清理模型资源。"""
        self._model = None
        log.info("Moshi handler teardown complete")
        # 不调用 super().teardown() —— 基类 teardown 可能假设 transformers 资源

    # ------------------------------------------------------------------
    # Generation
    # ------------------------------------------------------------------

    def _generate(
        self,
        chat: Any,  # Chat 类型，避免顶层 import
        language_code: Optional[str],
        gen: Optional[int],
        ctx: StreamContext,
        runtime_config: Any = None,
        response: Optional[RealtimeResponseCreateParams] = None,
    ) -> Iterator[LLMResponseChunk]:
        """Moshi 音频原生推理骨架。

        完整实现需要将 chat 历史转成 Moshi 能吃的音频上下文，然后用 ``moshi.generate()``
        直接产出音频波形 chunk，最后封装成 LLMResponseChunk 流。
        这是骨架版本：只输出一个占位文本 chunk 表示模型未加载。
        """
        from speech_to_speech.pipeline.messages import LLMResponseChunk

        ctx.input_tokens = 0
        tracker = active_turn_latency_tracker()
        if tracker is not None:
            tracker.start_llm()

        yield LLMResponseChunk(
            text=f"[Moshi handler skeleton — load model {self.model_name} to enable audio-native generation]",
            language_code=language_code,
            turn_id=ctx.turn_id,
            turn_revision=ctx.turn_revision,
        )
        ctx.stream_exhausted = True
        log.info("Moshi _generate complete (skeleton — audio generation not wired yet)")
