"""Chat Completions backend — 继承 responses-api 连接字段，仅覆盖 reasoning_effort 默认。"""

from dataclasses import dataclass, field
from typing import Optional

from speech_to_speech.arguments_classes.responses_api_language_model_arguments import (
    ResponsesApiLanguageModelHandlerArguments,
)


def _meta(**overrides):
    defaults = {
        "help": "", "hot_reloadable": False, "apply_target": "restart",
        "scope": "per-unit", "ui_hints": {"widget": "input", "advanced": False},
    }
    defaults.update(overrides)
    if "hot" in overrides: defaults["hot_reloadable"] = overrides["hot"]
    if "apply" in overrides: defaults["apply_target"] = overrides["apply"]
    return defaults


@dataclass
class ChatCompletionsLanguageModelHandlerArguments(ResponsesApiLanguageModelHandlerArguments):
    """chat-completions backend。

    继承 responses_api_base_url / api_key / stream / disable_thinking / model_name（均已标 hot=True）。
    仅 reasoning_effort 默认 None（Chat Completions 走 extra_body）。
    """

    responses_api_reasoning_effort: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Reasoning effort sent as extra_body={'reasoning_effort': ...}. "
                 "'none' / 'low' / 'medium' / 'high'. None = fall back to disable_thinking.",
            hot=True, apply="handler", scope="per-unit",
            ui_hints={"widget": "select", "advanced": True},
        ),
    )
