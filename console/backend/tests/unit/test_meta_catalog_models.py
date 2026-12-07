from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.meta_catalog import MetaCatalogConsoleEntry, MetaCatalogEntry


def test_entry_defaults(db_session):
    row = MetaCatalogEntry(
        stage="llm",
        backend="qwen3",
        name="model_name",
        param_type="string",
        effect="startup",
        exposure="basic",
    )
    db_session.add(row)
    db_session.commit()
    assert row.is_deleted is False
    assert row.deleted_at is None
    assert isinstance(row.created_at, datetime)
    assert isinstance(row.updated_at, datetime)


def test_console_entry_requires_env_name(db_session):
    row = MetaCatalogConsoleEntry(
        stage="console",
        name="lb_mode",
        param_type="string",
        env_name="LB_MODE",
        effect="startup",
        exposure="basic",
    )
    db_session.add(row)
    db_session.commit()
    assert row.env_name == "LB_MODE"
    assert row.choices_json == []
    assert row.source_priority == []


def test_soft_deleted_row_frees_unique_slot(db_session):
    first = MetaCatalogEntry(
        stage="tts",
        backend="voxcpm2",
        name="sample_rate",
        param_type="integer",
        effect="startup",
        exposure="basic",
    )
    db_session.add(first)
    db_session.commit()
    first.is_deleted = True
    first.deleted_at = datetime.now(timezone.utc)
    db_session.commit()

    second = MetaCatalogEntry(
        stage="tts",
        backend="voxcpm2",
        name="sample_rate",
        param_type="integer",
        effect="startup",
        exposure="basic",
    )
    db_session.add(second)
    db_session.commit()
    assert second.id != first.id


def test_live_duplicate_rejected(db_session):
    for _ in range(2):
        db_session.add(
            MetaCatalogEntry(
                stage="vad",
                backend="qwen3",
                name="min_silence_ms",
                param_type="integer",
                effect="startup",
                exposure="basic",
            )
        )
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_updated_at_refreshes_on_update(db_session):
    row = MetaCatalogEntry(
        stage="llm",
        backend="qwen3",
        name="model_name",
        param_type="string",
        effect="startup",
        exposure="basic",
    )
    db_session.add(row)
    db_session.commit()
    before = row.updated_at

    row.what = "改过了"
    db_session.commit()
    db_session.refresh(row)

    assert row.updated_at > before
