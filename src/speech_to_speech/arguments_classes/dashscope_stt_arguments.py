"""DashScope STT backend arguments.

config_prefix="dashscope_stt" 所以字段名都带 ``dashscope_stt_`` 前缀，
``normalize_config`` 会自动去掉前缀变成 handler kwargs。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from speech_to_speech.arguments_classes.hotword_support import HotwordSupportMixin


def _meta(**overrides):
    """P0 metadata 辅助：合并 help + P0 新字段，避免每个 field 里写重复结构。"""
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
class DashScopeSTTHandlerArguments(HotwordSupportMixin):
    """DashScope STT 后端配置（通过 OpenAI 兼容端点 /v1/audio/transcriptions 接入）。"""

    # ---- 远程连接 ----
    dashscope_stt_api_key: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="DashScope API key。留空则从 DASHSCOPE_API_KEY 环境变量读取。",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    dashscope_stt_base_url: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="DashScope 兼容端点 base URL。默认 https://dashscope.aliyuncs.com/compatible-mode/v1",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    dashscope_stt_model_name: str = field(
        default="paraformer-v2",
        metadata=_meta(
            help="DashScope STT 模型名，例如 paraformer-v2 / paraformer-v1 /  SenseVoice 系列。",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    dashscope_stt_language: str = field(
        default="auto",
        metadata=_meta(
            help="识别语言提示。auto 自动检测，zh 中文，en 英文。",
            hot=True, apply="handler",
            ui_hints={"widget": "select", "advanced": False},
            choices=("auto", "zh", "en"),
        ),
    )

    # ---- 推理 ----
    dashscope_stt_enable_itn: bool = field(
        default=True,
        metadata=_meta(
            help="是否启用 inverse text normalization（数字、时间等口语化形式转回书面形式）。",
            hot=True, apply="handler",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    dashscope_stt_stream: bool = field(
        default=False,
        metadata=_meta(
            help="是否启用流式识别。DashScope 兼容端点暂不支持流式，保持 False。",
            hot=True, apply="handler",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    dashscope_stt_request_timeout_s: float = field(
        default=60.0,
        metadata=_meta(
            help="单请求超时秒数。",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
            min=1.0, max=300.0,
        ),
    )

    # ---- audio ----
    dashscope_stt_sample_rate: int = field(
        default=16000,
        metadata=_meta(
            help="上传音频采样率。流水线内部统一 16 kHz，保留字段用于对接自定义上游。",
            hot=False, apply="restart",
            ui_hints={"widget": "select", "advanced": True},
            choices=(8000, 16000),
        ),
    )

    # ---- 从 HotwordSupportMixin 继承：hotwords / instruction ----
