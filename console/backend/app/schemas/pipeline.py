"""Request models for the pipeline editor API (M3 Task E)."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class PipelineDraftPutRequest(BaseModel):
    document: dict[str, Any]
    baseVersion: int
    draftRevision: int | None = None


class PipelineValidateRequest(BaseModel):
    document: dict[str, Any] | None = None
    environ: dict[str, str] | None = None
    mode: str | None = None


class PipelineDiffRequest(BaseModel):
    source: dict[str, Any]
    target: dict[str, Any]


class PipelinePublishRequest(BaseModel):
    baseVersion: int | None = None
    note: str = Field(default="", max_length=500)


class PipelineMergeParamRequest(BaseModel):
    profile: str
