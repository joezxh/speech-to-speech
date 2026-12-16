"""Model backend schema（后端实现管理，camelCase 用户态契约）。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

BackendKind = Literal["stt", "llm", "tts", "vad"]
BackendStatus = Literal["implemented", "planned", "deprecated"]


class MdlBackendCreate(BaseModel):
    backendName: str = Field(..., min_length=1, max_length=128, description="后端唯一标识，如 llm.custom")
    kind: BackendKind
    displayName: str = Field(default="", max_length=128)
    description: str = Field(default="", max_length=512)
    configPrefix: str = Field(default="", max_length=64)
    vramMb: int | None = Field(default=None, ge=0)
    capabilities: dict = Field(default_factory=dict)
    requiredExtra: str | None = Field(default=None, max_length=64)
    paramSchema: dict = Field(default_factory=dict)
    status: BackendStatus = "implemented"
    docUrl: str | None = Field(default=None, max_length=512)
    notes: str = Field(default="", max_length=1024)


class MdlBackendUpdate(BaseModel):
    """只更新显式传入字段：同步字段越权由仓储按 source 判定，backendName 不可改名。"""

    model_config = ConfigDict(extra="forbid")

    kind: BackendKind | None = None
    displayName: str | None = Field(default=None, max_length=128)
    description: str | None = Field(default=None, max_length=512)
    configPrefix: str | None = Field(default=None, max_length=64)
    vramMb: int | None = Field(default=None, ge=0)
    capabilities: dict | None = None
    requiredExtra: str | None = Field(default=None, max_length=64)
    paramSchema: dict | None = None
    status: BackendStatus | None = None
    docUrl: str | None = Field(default=None, max_length=512)
    notes: str | None = Field(default=None, max_length=1024)
