"""字典表种子数据与 ORM/服务契约单测（TDD）。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.db.base import Base
from app.models.metadata_dictionary import CATEGORIES, LOCALES, MetadataDictionary
from app.services import metadata_dictionary_service

SEED = Path(__file__).resolve().parents[2] / "app" / "seed_data" / "metadata_dictionary.json"


def _seed() -> dict:
    return json.loads(SEED.read_text(encoding="utf-8"))


def test_table_is_registered_with_expected_columns():
    table = Base.metadata.tables["mdl_metadata_dictionary"]
    assert {"category", "code", "locale", "model_id", "label", "sort_order", "enabled"} <= set(table.columns.keys())


def test_categories_are_exactly_five():
    assert set(CATEGORIES) == {"voice", "language", "emotion", "dialect", "speed"}


def test_seed_has_every_category_and_both_locales_per_code():
    payload = _seed()
    assert set(payload["categories"]) == set(CATEGORIES)
    assert set(payload["locales"]) == set(LOCALES)
    for item in payload["items"]:
        assert item["category"] in CATEGORIES
        assert item["model_id"] == ""
        assert set(item["labels"]) == set(LOCALES), item["code"]
        assert all(str(v).strip() for v in item["labels"].values())


def test_seed_codes_unique_within_category():
    payload = _seed()
    seen: set[tuple[str, str]] = set()
    for item in payload["items"]:
        key = (item["category"], item["code"])
        assert key not in seen, key
        seen.add(key)


def test_emotion_seed_matches_model_capability_constants():
    from app.services.model_capability import EMOTIONS

    payload = _seed()
    emotions = {i["code"] for i in payload["items"] if i["category"] == "emotion"}
    assert emotions == set(EMOTIONS)


def _row(code, locale, label, sort_order=20):
    return MetadataDictionary(
        category="emotion", code=code, locale=locale, label=label,
        sort_order=sort_order, enabled=True,
    )


def test_to_options_picks_target_locale_and_sorts():
    rows = [
        _row("happy", "en-US", "Happy", 20),
        _row("neutral", "en-US", "Neutral", 10),
    ]
    options = metadata_dictionary_service.to_options(rows, locale="en-US")
    assert options == [
        {"code": "neutral", "label": "Neutral", "sortOrder": 10},
        {"code": "happy", "label": "Happy", "sortOrder": 20},
    ]


def test_to_options_falls_back_when_locale_missing():
    rows = [_row("happy", "zh-CN", "开心", 20)]
    options = metadata_dictionary_service.to_options(rows, locale="en-US")
    assert options == [{"code": "happy", "label": "开心", "sortOrder": 20}]


def test_to_options_prefers_model_specific_label_then_global():
    def _model_row(model_id, locale, label):
        row = _row("happy", locale, label)
        row.model_id = model_id
        return row

    rows = [
        _model_row("", "zh-CN", "开心（通用）"),
        _model_row("tts-a", "zh-CN", "开心（A）"),
    ]
    assert metadata_dictionary_service.to_options(rows, "zh-CN", model_id="tts-a") == [
        {"code": "happy", "label": "开心（A）", "sortOrder": 20}
    ]
    assert metadata_dictionary_service.to_options(rows, "zh-CN", model_id="tts-b") == [
        {"code": "happy", "label": "开心（通用）", "sortOrder": 20}
    ]
