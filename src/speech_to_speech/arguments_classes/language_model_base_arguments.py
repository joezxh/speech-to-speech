"""LLM 基类参数 — 被 ResponsesApi / ChatCompletions / Transformers / MLX / Zerogpu 共同继承。

P0 策略：基类字段只标注「语义上天然可热改」的项。子类若有更精确的约束可 override。
  - init_chat_prompt / enable_lang_prompt / llm_current_date / llm_timezone / compact_history / chat_size / stream_batch_sentences → hot=True, apply="handler"
  - model_name 由子类各标（远程=hot，本地=restart）
  - user_role / init_chat_role → hot=True（字符串，无副作用）

P3：PersonaSupportMixin / AgentSupportMixin 已注入，persona_role / persona_style / persona_template /
    default_tools / tool_auto_detect / max_tool_rounds 全部 hot=True, apply="handler"。
"""

from dataclasses import dataclass, field
from typing import Optional

from speech_to_speech.arguments_classes.agent_support import AgentSupportMixin, PersonaSupportMixin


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
class LanguageModelBaseArguments(PersonaSupportMixin, AgentSupportMixin):
    model_name: str = field(
        default="Qwen/Qwen3.5-4B",
        metadata=_meta(help="Pretrained language model identifier. Remote backends can hot-switch; local backends require restart.",
                        hot=False, apply="restart", ui_hints={"widget": "input", "advanced": False}),
    )
    user_role: str = field(
        default="user",
        metadata=_meta(help="Role assigned to user messages. Default 'user'.",
                        hot=True, apply="handler", ui_hints={"widget": "input", "advanced": True}),
    )
    init_chat_role: str = field(
        default="system",
        metadata=_meta(help="Role for the initial chat prompt. Default 'system'.",
                        hot=True, apply="handler", ui_hints={"widget": "input", "advanced": True}),
    )
    init_chat_prompt: str = field(
        default="You are a helpful and friendly AI assistant. You are polite, respectful, and aim to provide concise responses of less than 20 words.",
        metadata=_meta(help="Initial system prompt / persona definition. Most impactful hot-reloadable field.",
                        hot=True, apply="handler", scope="per-session",
                        ui_hints={"widget": "textarea", "advanced": False}),
    )
    chat_size: int = field(
        default=30,
        metadata={
            "help": "Max conversation turns kept in context.",
            "min": 1, "max": 100,
            "hot_reloadable": True, "apply_target": "handler",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    stream_batch_sentences: int = field(
        default=3,
        metadata={
            "help": "Sentences to batch before streaming yield. 1 = sentence-by-sentence.",
            "min": 1, "max": 20,
            "hot_reloadable": True, "apply_target": "handler",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    enable_lang_prompt: bool = field(
        default=False,
        metadata=_meta(help="Inject per-turn 'reply in <lang>' instruction into the system prompt.",
                        hot=True, apply="handler", ui_hints={"widget": "switch", "advanced": True}),
    )
    llm_current_date: bool = field(
        default=False,
        metadata=_meta(help="Prepend today's date to system prompt.",
                        hot=True, apply="handler", ui_hints={"widget": "switch", "advanced": True}),
    )
    llm_timezone: Optional[str] = field(
        default=None,
        metadata=_meta(help="IANA timezone for --llm_current_date.",
                        hot=True, apply="handler", ui_hints={"widget": "input", "advanced": True}),
    )
    compact_history: bool = field(
        default=True,
        metadata=_meta(help="Summarize older turns in background when chat exceeds chat_size.",
                        hot=True, apply="handler", ui_hints={"widget": "switch", "advanced": True}),
    )
