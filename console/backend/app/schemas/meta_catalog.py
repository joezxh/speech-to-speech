"""参数元数据 CRUD 的请求/响应模型（设计 2026-12-07 §3.4）。

两段字段不同，用两个请求模型分别承载；`source` 字段决定用哪个。
`catalog_version` / `generated_from` / `generated_at` 由后端维护，客户端不可提交。
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

EXPOSURES = ("basic", "advanced", "expert", "ops")
EFFECTS = ("startup", "hot", "both")
PARAM_TYPES = ("string", "integer", "float", "boolean", "array", "object", "fixed", "list")


class _EntryBase(BaseModel):
    stage: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=128)
    param_type: str = Field(min_length=1, max_length=16)
    default_value: str | None = None
    choices_json: list[Any] = Field(default_factory=list)
    is_required: bool = False
    source_priority: list[str] = Field(default_factory=list)
    effect: str = Field(min_length=1, max_length=16)
    exposure: str = Field(min_length=1, max_length=16)
    impact: str = Field(default="", max_length=32)
    change_cost: str = Field(default="", max_length=32)
    risk: str | None = None
    source_ref: str = Field(default="", max_length=255)
    what: str = Field(default="", max_length=255)

    @model_validator(mode="after")
    def _check_enums(self):
        if self.param_type not in PARAM_TYPES:
            raise ValueError(f"param_type 必须是 {', '.join(PARAM_TYPES)} 之一")
        if self.effect not in EFFECTS:
            raise ValueError(f"effect 必须是 {', '.join(EFFECTS)} 之一")
        if self.exposure not in EXPOSURES:
            raise ValueError(f"exposure 必须是 {', '.join(EXPOSURES)} 之一")
        return self


class ParametersEntryRequest(_EntryBase):
    """`parameters` 段条目：独有 backend / scope / anchor / product_baseline。"""

    backend: str | None = Field(default=None, max_length=64)
    scope: str = Field(default="", max_length=32)
    anchor: str = Field(default="", max_length=255)
    product_baseline: Any | None = None


class ConsoleEntryRequest(_EntryBase):
    """`console_parameters` 段条目：独有 env_name（必填）/ minimum / maximum。"""

    env_name: str = Field(min_length=1, max_length=64)
    minimum: float | None = None
    maximum: float | None = None

    @model_validator(mode="after")
    def _check_range(self):
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("minimum 不得大于 maximum")
        return self


class MetaCatalogListQuery(BaseModel):
    source: Literal["parameters", "console"]
    stage: str | None = None
    backend: str | None = None
    exposure: str | None = None
    q: str | None = None
    include_deleted: bool = False
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1, le=200)
