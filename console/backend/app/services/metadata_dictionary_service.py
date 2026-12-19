"""字典表服务：下拉分组读取 + 管理端分页 CRUD。"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterable

from sqlalchemy.orm import Session

from app.models.metadata_dictionary import CATEGORIES, LOCALES, MetadataDictionary
from app.repositories.metadata_dictionary_repository import MetadataDictionaryRepository

DEFAULT_LOCALE = "zh-CN"


class MetadataDictionaryError(ValueError):
    """非法查询参数（category/locale）。"""


def _validate_locale(locale: str) -> str:
    if locale not in LOCALES:
        raise MetadataDictionaryError(f"unknown locale {locale!r}")
    return locale


def to_options(
    rows: Iterable[MetadataDictionary], locale: str, *, model_id: str | None = None
) -> list[dict[str, Any]]:
    """把同一类别的行按 code 聚合：目标 locale 优先、指定模型优先、通用条目兜底。

    排序按 sort_order 升序、code 升序，保证输出稳定。
    """
    by_code: dict[str, list[MetadataDictionary]] = defaultdict(list)
    for row in rows:
        by_code[row.code].append(row)

    def rank(row: MetadataDictionary) -> tuple[int, int, int]:
        locale_rank = 0 if row.locale == locale else 1
        if model_id:
            model_rank = 0 if row.model_id == model_id else (1 if not row.model_id else 2)
        else:
            model_rank = 0
        return locale_rank, model_rank, row.sort_order

    options: list[dict[str, Any]] = []
    for code, code_rows in by_code.items():
        chosen = min(code_rows, key=rank)
        options.append({"code": code, "label": chosen.label, "sortOrder": chosen.sort_order})
    options.sort(key=lambda o: (o["sortOrder"], o["code"]))
    return options


def list_groups(
    db: Session,
    *,
    category: str | None = None,
    locale: str = DEFAULT_LOCALE,
    model_id: str = "",
) -> dict[str, Any]:
    locale = _validate_locale(locale)
    if category is not None and category not in CATEGORIES:
        raise MetadataDictionaryError(f"unknown category {category!r}")
    model_id = str(model_id or "")

    rows = MetadataDictionaryRepository(db).list_rows(category=category, locale=None)
    # 下拉候选：未指定模型时只给通用条目；指定模型时该模型条目优先、通用条目兜底。
    rows = [r for r in rows if (r.model_id in ("", model_id) if model_id else not r.model_id)]
    categories = (category,) if category is not None else CATEGORIES
    groups: dict[str, list[dict[str, Any]]] = {}
    for cat in categories:
        cat_rows = [r for r in rows if r.category == cat]
        if cat_rows:
            groups[cat] = to_options(cat_rows, locale, model_id=model_id or None)
    return {"locale": locale, "groups": groups}


def page_rows(
    db: Session,
    *,
    category: str | None = None,
    locale: str | None = None,
    model_id: str | None = None,
    q: str | None = None,
    include_deleted: bool = False,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    repo = MetadataDictionaryRepository(db)
    total = repo.count(
        category=category, locale=locale, model_id=model_id, q=q,
        include_deleted=include_deleted,
    )
    rows = repo.list_rows(
        category=category,
        locale=locale,
        model_id=model_id,
        q=q,
        include_deleted=include_deleted,
        include_disabled=True,  # 管理端要看到停用行，才能重新启用
        offset=(page - 1) * page_size,
        limit=page_size,
    )
    from app.schemas.metadata_dictionary import row_to_json  # noqa: PLC0415

    return {
        "list": [row_to_json(r) for r in rows],
        "total": total,
        "page": page,
        "pageSize": page_size,
    }


def get_row(db: Session, row_id: int) -> dict[str, Any]:
    row = MetadataDictionaryRepository(db).get(row_id)
    if row is None:
        raise MetadataDictionaryError(f"条目不存在: {row_id}")
    from app.schemas.metadata_dictionary import row_to_json  # noqa: PLC0415

    return row_to_json(row)


def create_row(db: Session, *, category: str, code: str, locale: str, label: str,
               model_id: str = "", sort_order: int = 0, enabled: bool = True,
               description: str | None = None) -> dict[str, Any]:
    repo = MetadataDictionaryRepository(db)
    model_id = str(model_id or "")
    if repo.find_conflict(category=category, code=code, locale=locale, model_id=model_id) is not None:
        raise MetadataDictionaryError("同 category/code/locale/model 的条目已存在")
    row = repo.add(
        MetadataDictionary(
            category=category, code=code, locale=locale, model_id=model_id, label=label,
            sort_order=sort_order, enabled=enabled, description=description,
        )
    )
    from app.schemas.metadata_dictionary import row_to_json  # noqa: PLC0415

    return row_to_json(row)


def update_row(db: Session, row_id: int, **changes: Any) -> dict[str, Any]:
    """部分更新：只应用传入字段。changes 的键为 ORM 字段名（snake_case）。"""
    repo = MetadataDictionaryRepository(db)
    row = repo.get(row_id)
    if row is None:
        raise MetadataDictionaryError(f"条目不存在: {row_id}")
    allowed = {"category", "code", "locale", "model_id", "label", "sort_order", "enabled", "description"}
    changes = {k: v for k, v in changes.items() if k in allowed and v is not None}
    if "model_id" in changes:
        changes["model_id"] = str(changes["model_id"] or "")
    next_category = changes.get("category", row.category)
    next_code = changes.get("code", row.code)
    next_locale = changes.get("locale", row.locale)
    next_model_id = changes.get("model_id", row.model_id or "")
    conflict = repo.find_conflict(
        category=next_category, code=next_code, locale=next_locale,
        model_id=next_model_id, exclude_id=row_id,
    )
    if conflict is not None:
        raise MetadataDictionaryError("同 category/code/locale/model 的条目已存在")
    for key, value in changes.items():
        setattr(row, key, value)
    repo.commit(row)
    from app.schemas.metadata_dictionary import row_to_json  # noqa: PLC0415

    return row_to_json(row)


def delete_row(db: Session, row_id: int) -> None:
    repo = MetadataDictionaryRepository(db)
    row = repo.get(row_id)
    if row is None:
        raise MetadataDictionaryError(f"条目不存在: {row_id}")
    repo.soft_delete(row)
