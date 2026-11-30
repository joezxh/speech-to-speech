"""Request models for the pipeline editor API (M3 Task E)."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class PipeDraftPutRequest(BaseModel):
    document: dict[str, Any]
    baseVersion: int
    draftRevision: int | None = None


class PipeValidateRequest(BaseModel):
    document: dict[str, Any] | None = None
    environ: dict[str, str] | None = None
    mode: str | None = None


class PipeDiffRequest(BaseModel):
    source: dict[str, Any]
    target: dict[str, Any]


class PipePublishRequest(BaseModel):
    baseVersion: int | None = None
    note: str = Field(default="", max_length=500)


class PipeMergeParamRequest(BaseModel):
    profile: str
