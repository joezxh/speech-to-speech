"""前台设置字段目录（spec 2026-11-28 §后端 2）。

镜像原型 `console/design/console-refactor-demo.html` 的 `PARAM_TEMPLATES`
中 surface=front|both 的 7 条。它是**前端渲染表单的唯一依据**：label/hint
给的是 i18n key（前端 `t()` 解析），type/min/max/step/opts 决定控件，
patch 是 `session.update` 的下发路径。

能不能即时下发由 `hot_update_service.WHITELIST` 判定（`hot` 字段），
不在这里重复编码 —— 白名单只有一份。

`patchOwner` 解决原型照搬带来的坑：`init_chat_prompt` 与 `instructions`
共用 `instructions` 这条路径，`qwen3_tts_speaker` 与 `voice` 共用
`audio.output.voice`。owner = 该路径上目录顺序里的第一个 key（下发时
owner 优先，同组其余值只提示"被覆盖"，不丢数据）。

`labelKey` / `hintKey` 必须是 vue-i18n 能解析的**嵌套路径**，且任何一段
都不能是字符串叶子（否则 `t()` 会解析失败）。
"""

from __future__ import annotations

from typing import Any, TypedDict, cast

from app.services.hot_update_service import hot_whitelisted
from app.services.cfg_template_service import HOT_FIELDS

PLATFORMS = ["gpu", "npu", "amd", "cpu"]
TEXTAREA_MAX = 2000


class FrontField(TypedDict):
    key: str
    group: str
    type: str
    hot: bool
    patch: str
    catalogKey: str
    src: str
    default: Any
    min: float | None
    max: float | None
    step: float | None
    opts: Any
    labelKey: str
    hintKey: str
    platform: list[str]
    patchOwner: str


_RAW: list[dict[str, Any]] = [
    {
        "key": "thresh", "group": "vad", "type": "number",
        "min": 0, "max": 1, "step": 0.05, "default": 0.6,
        "catalogKey": "vad.thresh", "src": "§2.2 · vad_arguments.py:22",
        "labelKey": "tpl.field.thresh.label", "hintKey": "tpl.field.thresh.hint",
    },
    {
        "key": "min_silence_ms", "group": "vad", "type": "number",
        "min": 0, "max": 5000, "step": 50, "default": 450,
        "catalogKey": "vad.min_silence_ms", "src": "§2.2 · vad_arguments.py:34",
        "labelKey": "tpl.field.min_silence_ms.label", "hintKey": "tpl.field.min_silence_ms.hint",
    },
    {
        "key": "qwen3_asr_language", "group": "stt", "type": "select",
        "opts": ["auto", "zh", "en"], "default": "auto",
        "catalogKey": "stt.qwen3_asr_language", "src": "§3.2 · §7.5",
        "labelKey": "tpl.field.qwen3_asr_language.label", "hintKey": "tpl.field.qwen3_asr_language.hint",
    },
    {
        "key": "init_chat_prompt", "group": "llm", "type": "textarea",
        "default": "", "catalogKey": "llm.init_chat_prompt", "src": "§4.2 · §7.5",
        "labelKey": "tpl.field.init_chat_prompt.label", "hintKey": "settings.f.init_chat_prompt",
    },
    {
        "key": "instructions", "group": "llm", "type": "textarea",
        "default": "", "catalogKey": "llm.instructions", "src": "§7.5 · 客户端首帧",
        "labelKey": "tpl.field.instructions.label", "hintKey": "settings.f.instructions",
    },
    {
        "key": "qwen3_tts_speaker", "group": "tts", "type": "select",
        "opts": "voices", "default": "", "catalogKey": "tts.qwen3_tts_speaker",
        "src": "§5.2 · §7.5",
        "labelKey": "tpl.field.qwen3_tts_speaker.label", "hintKey": "tpl.field.qwen3_tts_speaker.hint",
    },
    {
        "key": "voice", "group": "tts", "type": "select",
        "opts": "voices", "default": "", "catalogKey": "tts.voice", "src": "§7.5 · 客户端首帧",
        "labelKey": "tpl.field.voice.label", "hintKey": "settings.f.voice",
    },
]


def _build() -> list[FrontField]:
    owners: dict[str, str] = {}
    for raw in _RAW:
        patch = HOT_FIELDS[raw["key"]]
        owners.setdefault(patch, raw["key"])
    out: list[FrontField] = []
    for raw in _RAW:
        patch = HOT_FIELDS[raw["key"]]
        entry = {
            "key": raw["key"], "group": raw["group"], "type": raw["type"],
            "hot": hot_whitelisted(patch), "patch": patch,
            "catalogKey": raw["catalogKey"], "src": raw["src"],
            "default": raw["default"],
            "min": raw.get("min"), "max": raw.get("max"), "step": raw.get("step"),
            "opts": raw.get("opts"), "labelKey": raw["labelKey"], "hintKey": raw["hintKey"],
            "platform": list(PLATFORMS), "patchOwner": owners[patch],
        }
        out.append(cast(FrontField, entry))
    return out


FIELD_CATALOG: list[FrontField] = _build()
FIELD_BY_KEY: dict[str, FrontField] = {field["key"]: field for field in FIELD_CATALOG}


def defaults() -> dict[str, Any]:
    """默认值快照：未存过的键回落到这里。"""
    return {field["key"]: field["default"] for field in FIELD_CATALOG}


def field_out(field: FrontField) -> dict[str, Any]:
    """出参（键名与 FrontField 一致，不再改名）。"""
    return dict(field)
