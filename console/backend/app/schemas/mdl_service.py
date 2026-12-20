"""服务注册 API 请求模型。

边界约定（0060 契约）：

- ``port`` 只允许 1..65535 或 null；
- ``endpoint`` 非空时必须是 http/https/ws/wss 绝对 URL；
- ``state`` 只允许 registered/draining；
- ``serviceKey`` 仅创建时可给，缺省回退为 ``serviceId``，更新不可改；
- ``source`` / ``createdAt`` / ``updatedAt`` 不接受普通写接口注入，
  因此不出现在输入模型中（pydantic 默认忽略额外字段）。
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

#: endpoint 允许的 URL scheme。
ENDPOINT_SCHEMES = ("http", "https", "ws", "wss")

#: service.state 允许值，与模型 CHECK 约束保持一致。
ServiceState = Literal["registered", "draining"]


def _validate_endpoint(value: str | None) -> str | None:
    if value is None:
        return None
    endpoint = value.strip()
    if not endpoint:
        return ""
    from urllib.parse import urlparse

    parsed = urlparse(endpoint)
    if parsed.scheme.lower() not in ENDPOINT_SCHEMES or not parsed.netloc:
        raise ValueError(
            "endpoint 必须是 http/https/ws/wss 绝对 URL，例如 http://127.0.0.1:8000"
        )
    return endpoint


def _validate_state(value: str | None) -> str | None:
    if value is None:
        return None
    if value not in ("registered", "draining"):
        raise ValueError("state 只允许 registered 或 draining")
    return value


class MdlServiceCreate(BaseModel):
    serviceId: str = Field(min_length=1, max_length=128)
    #: 机器本地稳定身份键；不传时由服务层回填为 serviceId。
    serviceKey: str | None = Field(default=None, max_length=128)
    machineId: str = Field(default="", max_length=64)
    kind: str = Field(default="pipeline", max_length=32)
    engine: str = Field(default="", max_length=64)
    port: int | None = Field(default=None, ge=1, le=65535)
    endpoint: str = Field(default="", max_length=255)
    state: ServiceState = "registered"
    regInfo: dict[str, Any] = Field(default_factory=dict)
    #: 非空时会 upsert 一条 (machineId, serviceId) 的 mdl_deployment。
    modelCardId: str | None = Field(default=None, max_length=128)

    @field_validator("serviceId", "serviceKey", "machineId", "kind", "engine", mode="before")
    @classmethod
    def _strip_strings(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("endpoint")
    @classmethod
    def _endpoint_valid(cls, value: str) -> str:
        return _validate_endpoint(value) or ""

    @field_validator("state")
    @classmethod
    def _state_valid(cls, value: str) -> str:
        return _validate_state(value) or "registered"


class MdlServiceUpdate(BaseModel):
    # 注意：serviceKey 不在更新模型中，普通 PUT/PATCH 不允许修改稳定身份键。
    machineId: str | None = Field(default=None, max_length=64)
    kind: str | None = Field(default=None, max_length=32)
    engine: str | None = Field(default=None, max_length=64)
    port: int | None = Field(default=None, ge=1, le=65535)
    endpoint: str | None = Field(default=None, max_length=255)
    state: ServiceState | None = None
    regInfo: dict[str, Any] | None = None
    #: 显式 null/空串表示清空部署的模型关联；缺省（exclude_unset）表示不变。
    modelCardId: str | None = Field(default=None, max_length=128)

    @field_validator("machineId", "kind", "engine", mode="before")
    @classmethod
    def _strip_strings(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("endpoint")
    @classmethod
    def _endpoint_valid(cls, value: str | None) -> str | None:
        return _validate_endpoint(value)

    @field_validator("state")
    @classmethod
    def _state_valid(cls, value: str | None) -> str | None:
        return _validate_state(value)
