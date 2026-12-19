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
    metadataSchemaVersion: int | None = Field(default=None, ge=1)
    voiceCapabilities: dict[str, Any] | None = None
    emotionCapabilities: dict[str, Any] | None = None
    languageCapabilities: dict[str, Any] | None = None
    dialectCapabilities: dict[str, Any] | None = None
    speedCapabilities: dict[str, Any] | None = None


class MdlSyncIn(BaseModel):
    """按机器采集：machineIds 为空时保持全量广播。"""

    machineIds: list[str] = Field(default_factory=list)
    timeoutSec: float | None = Field(default=None, gt=0, le=120)


class MdlCardCreate(BaseModel):
    """控制台手动注册模型卡片：最少提供 model_id / name / kind，其余字段可选。"""

    modelId: str = Field(max_length=128)
    name: str | None = Field(default=None, max_length=128)
    kind: str | None = Field(default=None, max_length=16)
    kinds: list[str] | None = Field(default=None, max_length=16)
    version: str | None = Field(default=None, max_length=64)
    providerId: str | None = Field(default=None, max_length=64)
    repoId: str | None = Field(default=None, max_length=256)
    backendName: str | None = Field(default=None, max_length=128)
    weightFormat: str | None = Field(default=None, max_length=32)
    minVramGb: float | None = Field(default=None, ge=0, le=100000)
    license: str | None = Field(default=None, max_length=128)
    notes: str | None = Field(default=None, max_length=2048)
    modelNames: str | None = Field(default=None, max_length=2048)
    modelFileNames: str | None = Field(default=None, max_length=512)
    deployment: str | None = Field(default=None, max_length=16)
    metadataSchemaVersion: int | None = Field(default=None, ge=1)
    voiceCapabilities: dict[str, Any] | None = None
    emotionCapabilities: dict[str, Any] | None = None
    languageCapabilities: dict[str, Any] | None = None
    dialectCapabilities: dict[str, Any] | None = None
    speedCapabilities: dict[str, Any] | None = None


class ModelPreviewRequest(BaseModel):
    text: str = Field(default="你好，这是当前模型的效果预览。", max_length=2000)
    stage: str = Field(default="tts", max_length=16)
    language: str | None = Field(default=None, max_length=32)
    dialect: str | None = Field(default=None, max_length=64)
    voiceMode: str | None = Field(default=None, max_length=16)
    voiceId: str | None = Field(default=None, max_length=128)
    emotionMode: str | None = Field(default=None, max_length=16)
    emotion: str | None = Field(default=None, max_length=32)
    emotionIntensity: float | None = Field(default=None, ge=0, le=1)
    speed: float | None = Field(default=None, ge=0.25, le=4.0)


class OpsAgentModelCardsIn(BaseModel):
    cards: list[dict[str, Any]] = Field(default_factory=list)
    backends: list[dict[str, Any]] = Field(default_factory=list)


class OpsAgentModelDeploymentsIn(BaseModel):
    deployments: list[dict[str, Any]] = Field(default_factory=list)
