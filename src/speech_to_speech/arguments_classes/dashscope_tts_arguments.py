"""DashScope TTS backend arguments.

config_prefix="dashscope_tts" 所以字段名都带 ``dashscope_tts_`` 前缀，
``normalize_config`` 会自动去掉前缀变成 handler kwargs，直接传给
OpenAICompatibleTTSHandler.setup()。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from speech_to_speech.arguments_classes.hotword_support import PronunciationSupportMixin


def _meta(**overrides):
    """Metadata 辅助：合并 defaults + 覆盖，避免每个 field 里写重复结构。"""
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
class DashScopeTTSHandlerArguments(PronunciationSupportMixin):
    """DashScope TTS 后端配置（通过 OpenAI 兼容端点 /compatible-mode/v1 接入）。"""

    # ---- 远程连接 ----
    dashscope_tts_api_key: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="DashScope API key。留空则从 DASHSCOPE_API_KEY 环境变量读取。",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    dashscope_tts_base_url: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="DashScope 兼容端点 base URL。默认 https://dashscope.aliyuncs.com/compatible-mode/v1",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    dashscope_tts_model: str = field(
        default="cosyvoice-clone-v1",
        metadata=_meta(
            help="DashScope TTS 模型名，例如 cosyvoice-clone-v1 / cosyvoice-v1 / cosyvoice-v2。",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )

    # ---- 合成 ----
    dashscope_tts_voice: str = field(
        default="cherry",
        metadata=_meta(
            help="DashScope 内置语音名称。如 cherry / ethan / aiden 等。",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    dashscope_tts_speed: float = field(
        default=1.0,
        metadata=_meta(
            help="语速倍率，1.0 为正常速度。",
            hot=True, apply="handler",
            ui_hints={"widget": "slider", "advanced": False},
        ),
    )
    dashscope_tts_stream: bool = field(
        default=True,
        metadata=_meta(
            help="是否启用流式合成。",
            hot=False, apply="restart",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
