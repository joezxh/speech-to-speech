"""Model provider schema（供应商配置，camelCase 契约）。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ProviderType = Literal["self", "openai", "bailian", "azure", "anthropic", "custom"]


class ProviderBase(BaseModel):
    providerId: str = Field(..., max_length=64, description="供应商唯一标识，如 'self' / 'openai' / 'bailian'")
    name: str = Field(default="", max_length=128, description="供应商显示名称")
    type: ProviderType = Field(default="self", description="供应商类型")
    apikey: str | None = Field(default=None, max_length=2048, description="API Key")
    baseurl: str | None = Field(default=None, max_length=512, description="API 基础地址")
    timeoutSec: float | None = Field(default=None, ge=0, le=600, description="请求超时秒数")
    retryPolicy: dict = Field(default_factory=dict, description="重试策略配置")
    extraConfig: dict = Field(default_factory=dict, description="扩展配置")
    notes: str = Field(default="", max_length=2048, description="备注")


class ProviderCreate(ProviderBase):
    pass


class ProviderUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    type: ProviderType | None = None
    apikey: str | None = Field(default=None, max_length=2048)
    baseurl: str | None = Field(default=None, max_length=512)
    timeoutSec: float | None = Field(default=None, ge=0, le=600)
    retryPolicy: dict | None = None
    extraConfig: dict | None = None
    notes: str | None = Field(default=None, max_length=2048)


class ProviderRead(ProviderBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    createdAt: datetime
    updatedAt: datetime


class ProviderMasked(ProviderBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    createdAt: datetime
    updatedAt: datetime
    _MASKED: str = "******"


class ModelCardWithProvider(BaseModel):
    """模型卡片 + 关联的供应商简要信息。"""

    id: int
    model_id: str
    name: str = ""
    kind: str = ""
    provider_id: str | None = None
    provider_name: str | None = None
    provider_type: str | None = None
    backend_name: str = ""
    deployment: str = "local"
    managed_status: str = "enabled"
    status: str = "available"
    synced_at: datetime | None = None
    created_at: datetime
    updated_at: datetime