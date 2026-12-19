"""字典表接口的查询、写入与响应模型。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.models.metadata_dictionary import CATEGORIES, LOCALES


class MetadataDictionaryQuery(BaseModel):
    """下拉分组读取（GET /metadata-dictionary）。"""

    category: str | None = None
    locale: str = Field(default="zh-CN")
    model_id: str = Field(default="", max_length=128)

    @field_validator("category")
    @classmethod
    def _check_category(cls, value: str | None) -> str | None:
        if value is not None and value not in CATEGORIES:
            raise ValueError(f"category 必须是 {', '.join(CATEGORIES)} 之一")
        return value

    @field_validator("locale")
    @classmethod
    def _check_locale(cls, value: str) -> str:
        if value not in LOCALES:
            raise ValueError(f"locale 必须是 {', '.join(LOCALES)} 之一")
        return value


class MetadataDictionaryListQuery(BaseModel):
    """管理端分页列表（GET /metadata-dictionary/entries）。"""

    category: str | None = None
    locale: str | None = None
    model_id: str | None = None
    q: str | None = None
    include_deleted: bool = False
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1, le=200)

    @field_validator("category")
    @classmethod
    def _check_category(cls, value: str | None) -> str | None:
        if value is not None and value not in CATEGORIES:
            raise ValueError(f"category 必须是 {', '.join(CATEGORIES)} 之一")
        return value

    @field_validator("locale")
    @classmethod
    def _check_locale(cls, value: str | None) -> str | None:
        if value is not None and value not in LOCALES:
            raise ValueError(f"locale 必须是 {', '.join(LOCALES)} 之一")
        return value


class MetadataDictionaryWrite(BaseModel):
    """新增/更新的写入字段（camelCase 入参，后端映射 snake_case）。"""

    category: str = Field(min_length=1, max_length=32)
    code: str = Field(min_length=1, max_length=128)
    locale: str = Field(min_length=1, max_length=16)
    model_id: str = Field(default="", max_length=128, alias="modelId")
    label: str = Field(min_length=1, max_length=128)
    sort_order: int = Field(default=0, alias="sortOrder")
    enabled: bool = True
    description: str | None = None

    model_config = {"populate_by_name": True}

    @field_validator("category")
    @classmethod
    def _check_category(cls, value: str) -> str:
        if value not in CATEGORIES:
            raise ValueError(f"category 必须是 {', '.join(CATEGORIES)} 之一")
        return value

    @field_validator("locale")
    @classmethod
    def _check_locale(cls, value: str) -> str:
        if value not in LOCALES:
            raise ValueError(f"locale 必须是 {', '.join(LOCALES)} 之一")
        return value


class MetadataDictionaryUpdate(BaseModel):
    """更新字段（全部可选，仅更新传入项）。"""

    category: str | None = None
    code: str | None = None
    locale: str | None = None
    model_id: str | None = Field(default=None, max_length=128, alias="modelId")
    label: str | None = None
    sort_order: int | None = Field(default=None, alias="sortOrder")
    enabled: bool | None = None
    description: str | None = None

    model_config = {"populate_by_name": True}

    @field_validator("category")
    @classmethod
    def _check_category(cls, value: str | None) -> str | None:
        if value is not None and value not in CATEGORIES:
            raise ValueError(f"category 必须是 {', '.join(CATEGORIES)} 之一")
        return value

    @field_validator("locale")
    @classmethod
    def _check_locale(cls, value: str | None) -> str | None:
        if value is not None and value not in LOCALES:
            raise ValueError(f"locale 必须是 {', '.join(LOCALES)} 之一")
        return value


class MetadataDictionaryOption(BaseModel):
    code: str
    label: str
    sortOrder: int


class MetadataDictionaryData(BaseModel):
    locale: str
    groups: dict[str, list[MetadataDictionaryOption]]


def row_to_json(row: Any) -> dict[str, Any]:
    """ORM 行 → 管理端 JSON（camelCase 字段，含时间戳与软删状态）。"""
    return {
        "id": row.id,
        "category": row.category,
        "code": row.code,
        "locale": row.locale,
        "modelId": row.model_id or "",
        "label": row.label,
        "sortOrder": row.sort_order,
        "enabled": row.enabled,
        "description": row.description,
        "createdAt": row.created_at.isoformat() if row.created_at else None,
        "updatedAt": row.updated_at.isoformat() if row.updated_at else None,
        "isDeleted": row.is_deleted,
    }
