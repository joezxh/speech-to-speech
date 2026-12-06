from dataclasses import dataclass, field
from typing import Literal, Optional

from speech_to_speech.arguments_classes.language_model_base_arguments import LanguageModelBaseArguments


def _meta(**overrides):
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
class ResponsesApiLanguageModelHandlerArguments(LanguageModelBaseArguments):
    """OpenAI-compatible Responses API / Chat Completions backend.

    注：本类**继承** LanguageModelBaseArguments 的字段（model_name, init_chat_prompt, chat_size 等）。
    继承字段的 hot_reloadable 状态由基类决定（默认 False）；如需标记某继承字段为热改，
    请在本类中重新声明并覆盖 metadata，或在基类统一调整。
    """

    # ---- 远程 API 连接（均可热改：handler 重建 client 即可）----
    model_name: str = field(
        default="gpt-5.6-terra",
        metadata=_meta(
            help="Model identifier for the OpenAI-compatible API. "
                 "Default 'gpt-5.6-terra' is not audio-capable; --stt none requires an audio-input model.",
            hot=True, apply="handler", scope="per-unit",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    responses_api_api_key: Optional[str] = field(
        default=None,
        metadata=_meta(help="API key for authentication. Default None.",
                        hot=True, apply="handler", scope="per-unit",
                        ui_hints={"widget": "password", "advanced": False}),
    )
    responses_api_base_url: Optional[str] = field(
        default=None,
        metadata=_meta(help="Base URL for the OpenAI-compatible endpoint. None = OpenAI default.",
                        hot=True, apply="handler", scope="per-unit",
                        ui_hints={"widget": "input", "advanced": False}),
    )
    responses_api_stream: bool = field(
        default=True,
        metadata=_meta(help="Enable streaming responses. Default True.",
                        hot=True, apply="handler", scope="per-unit",
                        ui_hints={"widget": "switch", "advanced": True}),
    )
    responses_api_disable_thinking: bool = field(
        default=True,
        metadata=_meta(help="Disable provider-side thinking/reasoning when supported.",
                        hot=True, apply="handler", scope="per-unit",
                        ui_hints={"widget": "switch", "advanced": True}),
    )
    responses_api_reasoning_effort: Optional[str] = field(
        default="none",
        metadata=_meta(help="Reasoning effort level. 'none', 'low', 'medium', 'high'. Empty string omits it.",
                        hot=True, apply="handler", scope="per-unit",
                        ui_hints={"widget": "select", "advanced": True}),
    )
    responses_api_audio_max_tokens: int = field(
        default=256,
        metadata={
            "help": "Max tokens for audio-input LLM requests.",
            "min": 16, "max": 8192,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    responses_api_audio_temperature: float = field(
        default=0.0,
        metadata={
            "help": "Temperature for audio-input requests.",
            "min": 0.0, "max": 2.0,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "slider", "advanced": True},
        },
    )
    responses_api_audio_content_type: Literal["input_audio", "audio_url"] = field(
        default="input_audio",
        metadata={
            "choices": ("input_audio", "audio_url"),
            "help": "Audio content representation. Default 'input_audio'.",
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "select", "advanced": True},
        },
    )
    responses_api_audio_history_turns: int = field(
        default=1,
        metadata={
            "help": "Recent completed audio user turns retained in history.",
            "min": 0, "max": 10,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    responses_api_provider_unavailable_message: Optional[str] = field(
        default=None,
        metadata=_meta(help="Spoken message when upstream LLM endpoint is unavailable.",
                        hot=True, apply="handler", scope="per-unit",
                        ui_hints={"widget": "textarea", "advanced": True}),
    )
    responses_api_request_timeout_s: float = field(
        default=20.0,
        metadata={
            "help": "Request timeout (s). OpenAI SDK retries 2x, so provider silence ≈ 3x this.",
            "min": 1.0, "max": 300.0,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
