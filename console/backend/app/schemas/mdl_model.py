"""模型注册 API 的请求模型（用户态 camelCase，agent 态 snake_case）。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class MdlManagedUpdate(BaseModel):
    managedStatus: str | None = Field(default=None, max_length=16)
    managedNotes: str | None = Field(default=None, max_length=512)


class MdlCardUpdate(MdlManagedUpdate):
    """控制台编辑模型卡片：可选字段只更新显式传入的键（含显式 null）。"""

    name: str | None = Field(default=None, max_length=128)
    kind: str | None = Field(default=None, max_length=16)
    kinds: list[str] | None = Field(default=None, max_length=16)
    version: str | None = Field(default=None, max_length=64)
    provider: str | None = Field(default=None, max_length=128)
    repoId: str | None = Field(default=None, max_length=256)
    weightFormat: str | None = Field(default=None, max_length=32)
    minVramGb: float | None = Field(default=None, ge=0, le=100000)
    license: str | None = Field(default=None, max_length=128)
    notes: str | None = Field(default=None, max_length=2048)
    modelNames: str | None = Field(default=None, max_length=2048)
    modelFileNames: str | None = Field(default=None, max_length=512)
    deployment: str | None = Field(default=None, max_length=16)
    # 语音模型（kind=tts）的默认音色：写入音色表（source=builtin），便于开箱即用。
    defaultVoices: list[str] | None = Field(default=None, max_length=64)
    defaultVoiceLanguage: str | None = Field(default=None, max_length=16)


class MdlSyncIn(BaseModel):
    """按机器采集：machineIds 为空时保持全量广播。"""

    machineIds: list[str] = Field(default_factory=list)
    timeoutSec: float | None = Field(default=None, gt=0, le=120)


class OpsAgentModelCardsIn(BaseModel):
    cards: list[dict[str, Any]] = Field(default_factory=list)
    backends: list[dict[str, Any]] = Field(default_factory=list)


class OpsAgentModelDeploymentsIn(BaseModel):
    deployments: list[dict[str, Any]] = Field(default_factory=list)
