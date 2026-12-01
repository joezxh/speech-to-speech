"""参数使用范围（scope）解析。

catalog 条目的 `scope` 字段当前未被任何数据源填充，因此按 `stage` 推导：
模型相关 stage → model，pipeline 运行时 stage → pipeline，服务 stage → service，
其余 → global（机器节点全局）。catalog 可显式设置合法 `scope` 覆盖推导结果。
"""

from __future__ import annotations

from typing import Any

#: 合法 scope 取值，与前端子 tab 一一对应。
SCOPE_VALUES = {"global", "pipeline", "model", "service"}
DEFAULT_SCOPE = "global"

#: stage → scope 推导表。不在表中的 stage 回落 global。
STAGE_SCOPE: dict[str, str] = {
    "llm": "model",
    "stt": "model",
    "tts": "model",
    "vad": "model",
    "runtime": "pipeline",
    "server": "service",
    "client": "global",
    "deploy": "global",
    "env": "global",
}


def resolve_scope(entry: Any) -> str:
    """优先使用 catalog 显式 scope；否则按 stage 推导；未知回落 global。"""
    explicit = str(getattr(entry, "scope", "") or "").strip()
    if explicit in SCOPE_VALUES:
        return explicit
    stage = str(getattr(entry, "stage", "") or "").strip()
    return STAGE_SCOPE.get(stage, DEFAULT_SCOPE)
