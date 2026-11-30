"""模型注册 API 的请求模型（用户态 camelCase，agent 态 snake_case）。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class MdlManagedUpdate(BaseModel):
    managedStatus: str | None = Field(default=None, max_length=16)
    managedNotes: str | None = Field(default=None, max_length=512)


class OpsAgentModelCardsIn(BaseModel):
    cards: list[dict[str, Any]] = Field(default_factory=list)
    backends: list[dict[str, Any]] = Field(default_factory=list)


class OpsAgentModelDeploymentsIn(BaseModel):
    deployments: list[dict[str, Any]] = Field(default_factory=list)
