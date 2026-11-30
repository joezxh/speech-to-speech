from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CfgDraftPatchRequest(BaseModel):
    patch: dict[str, Any] = Field(min_length=1)
    baseVersion: int | None = None


class CfgPublishRequest(BaseModel):
    baseVersion: int | None = None
    note: str = Field(default="", max_length=500)


class CfgRollbackRequest(BaseModel):
    targetVersion: int
    note: str = Field(default="", max_length=500)
