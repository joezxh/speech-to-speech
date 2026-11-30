"""服务注册 API 请求模型。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class MdlServiceCreate(BaseModel):
    serviceId: str = Field(min_length=1, max_length=128)
    machineId: str = Field(default="", max_length=64)
    kind: str = Field(default="pipeline", max_length=32)
    engine: str = Field(default="", max_length=64)
    port: int | None = Field(default=None, ge=0, le=65535)
    endpoint: str = Field(default="", max_length=255)
    state: str = Field(default="registered", max_length=16)
    regInfo: dict[str, Any] = Field(default_factory=dict)
    modelCardId: str | None = Field(default=None, max_length=128)


class MdlServiceUpdate(BaseModel):
    machineId: str | None = Field(default=None, max_length=64)
    kind: str | None = Field(default=None, max_length=32)
    engine: str | None = Field(default=None, max_length=64)
    port: int | None = Field(default=None, ge=0, le=65535)
    endpoint: str | None = Field(default=None, max_length=255)
    state: str | None = Field(default=None, max_length=16)
    regInfo: dict[str, Any] | None = None
    modelCardId: str | None = Field(default=None, max_length=128)
