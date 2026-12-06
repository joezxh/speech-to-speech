"""跨 backend 可复用的 Agent/Persona 混入基类 — P3 参数增强。

P2 的 HotwordSupportMixin / PronunciationSupportMixin 负责 STT / TTS 的
热词和发音词典；本文件的 PersonaSupportMixin / AgentSupportMixin 负责
LLM 的 Persona 化和工具集预设。

使用方式：让各 backend 的 arguments 类在继承链里包含这些混入（Mixin
放在**最前面**以保证 MRO 优先匹配）。

    @dataclass
    class LanguageModelHandlerArguments(PersonaSupportMixin, LanguageModelBaseArguments):
        ...

每个混入基类都要提供完整的 P0 metadata（hot_reloadable=True, apply="handler"）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Optional


def _meta(**overrides):
    defaults = {
        "help": "", "hot_reloadable": False, "apply_target": "restart",
        "scope": "per-unit", "ui_hints": {"widget": "input", "advanced": False},
    }
    defaults.update(overrides)
    if "hot" in overrides:
        defaults["hot_reloadable"] = overrides["hot"]
    if "apply" in overrides:
        defaults["apply_target"] = overrides["apply"]
    return defaults


# ── PersonaSupportMixin ─────────────────────────────────────────────────────

# 预设 Persona 模板：{name: (role, style, description)}
# 让 UI 层和配置层有一致的可选值枚举
PERSONA_TEMPLATES: dict[str, dict[str, str]] = {
    "assistant": {
        "role": "helpful AI assistant",
        "style": "concise and friendly",
        "description": "默认角色。简短、友好、不过度解释。",
    },
    "customer_service": {
        "role": "professional customer service agent",
        "style": "warm and solution-oriented",
        "description": "客服角色。耐心、主动、以解决问题为导向。",
    },
    "tutor": {
        "role": "patient and knowledgeable tutor",
        "style": "encouraging and step-by-step",
        "description": "导师角色。鼓励式教学，循序渐进。",
    },
    "translator": {
        "role": "accurate bilingual translator",
        "style": "precise and natural",
        "description": "翻译角色。保留原意，译文自然。",
    },
    "code_reviewer": {
        "role": "senior software engineer",
        "style": "direct and educational",
        "description": "代码审查角色。直接给出问题和改进建议。",
    },
}


@dataclass
class PersonaSupportMixin:
    """LLM Persona 化增强字段。

    这三个字段会被 handler.setup() 读取，在 _apply_instructions() 阶段
    拼成 system prompt 的角色段。若同时设置了 init_chat_prompt，
    persona 角色段会放在 init_chat_prompt **前面**（角色定义优先，
    init_chat_prompt 相当于附加指令）。
    """

    persona_role: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="角色名 / 身份，如 'customer_service', 'tutor', 'senior software engineer'。"
                 "None 表示不覆盖默认角色定义。",
            hot=True, apply="handler", scope="per-session",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    persona_style: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="输出风格，如 'concise', 'warm', 'formal', 'step-by-step'。"
                 "None 表示不指定。",
            hot=True, apply="handler", scope="per-session",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    persona_template: Optional[Literal[
        "assistant", "customer_service", "tutor", "translator", "code_reviewer"
    ]] = field(
        default=None,
        metadata=_meta(
            help="预设 Persona 模板选择。选择后会自动填充 persona_role + persona_style，"
                 "也可单独设置 persona_role / persona_style 覆盖。",
            hot=True, apply="handler", scope="per-session",
            choices=tuple(PERSONA_TEMPLATES.keys()),
            ui_hints={"widget": "select", "advanced": False},
        ),
    )

    # ── 合成 Persona 文本（handler 基类调用）─────────────────────────────

    def build_persona_text(self) -> str | None:
        """把 persona 三个字段合成一段 system prompt 文本。

        优先级：persona_role / persona_style 直接值 > persona_template 模板值。
        如果都没设置 → 返回 None（不往 prompt 里加）。
        """
        role = self.persona_role
        style = self.persona_style

        # persona_template 提供默认值（被直接设置的字段覆盖）
        if self.persona_template and self.persona_template in PERSONA_TEMPLATES:
            tpl = PERSONA_TEMPLATES[self.persona_template]
            role = role or tpl.get("role")
            style = style or tpl.get("style")

        if not role and not style:
            return None

        parts: list[str] = []
        if role:
            parts.append(f"You are a {role}.")
        if style:
            parts.append(f"Adopt a {style} communication style.")
        return " ".join(parts)


# ── AgentSupportMixin ──────────────────────────────────────────────────────

@dataclass
class AgentSupportMixin:
    """LLM Agent 化增强字段（工具集预设）。

    这些字段会被 handler.setup() 读取，在 _apply_instructions() 阶段
    注入到 system prompt 的工具段或直接传给 runtime_config.session.tools。
    """

    default_tools: Optional[list[str]] = field(
        default=None,
        metadata=_meta(
            help="预设启用的工具名列表，如 ['search_web', 'get_weather']。"
                 "session 启动时会自动 merge 到 runtime_config.session.tools。"
                 "None 表示不预设。",
            hot=True, apply="handler", scope="per-session",
            ui_hints={"widget": "textarea", "advanced": False},
        ),
    )
    tool_auto_detect: bool = field(
        default=False,
        metadata=_meta(
            help="是否允许模型在回复中自动声明需要新工具。开启后 handler 会把 "
                 "模型的 tool_choice='auto' 请求映射到 runtime_config.session.tools 扩展。",
            hot=True, apply="handler", scope="per-session",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    max_tool_rounds: int = field(
        default=5,
        metadata={
            "help": "单次请求内最多工具调用轮数（防止无限 tool loop）。",
            "min": 1, "max": 20,
            "hot_reloadable": True, "apply_target": "handler",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
