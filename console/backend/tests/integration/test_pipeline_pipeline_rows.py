"""统一管线表（设计 2026-12-01 §5.3）草稿端点适配守卫。

既有契约由 test_pipeline_draft.py 全量把守（不改一行）；本文件断言切换后的
存储落点与响应增量字段：
- PUT draft 写入 pipe_pipeline 非模板行（pipe_draft 停用、保持为空）；
- GET draft 响应带 pipelineId / templateId / isTemplate。
"""
from __future__ import annotations

import pytest

from app.models.pipe_pipeline import PipePipeline
from tests.integration.test_pipeline_draft import (  # noqa: F401
    BASE_YAML,
    DRAFT_URL,
    V2_DOC,
    _auth,
    client,  # noqa: F401  (pytest fixture re-export)
)


def test_put_draft_writes_pipe_pipeline_row(client, db_session):
    h = _auth(client)
    resp = client.put(DRAFT_URL, json={"document": V2_DOC, "baseVersion": 0}, headers=h)
    assert resp.status_code == 200

    rows = db_session.query(PipePipeline).all()
    assert len(rows) == 1
    row = rows[0]
    assert row.profile == "prod"
    assert row.name == "prod"
    assert row.is_template is False
    assert row.template_id is None
    assert row.document == V2_DOC
    assert row.revision == 1
    assert row.updated_by == "alice"

    from app.models.pipe_draft import PipeDraft

    assert db_session.query(PipeDraft).count() == 0


def test_get_draft_exposes_pipeline_row_fields(client):
    h = _auth(client)
    empty = client.get(DRAFT_URL, headers=h).json()["data"]
    assert empty["pipelineId"] is None
    assert empty["templateId"] is None
    assert empty["isTemplate"] is False

    client.put(DRAFT_URL, json={"document": V2_DOC, "baseVersion": 0}, headers=h)
    fetched = client.get(DRAFT_URL, headers=h).json()["data"]
    assert fetched["pipelineId"] is not None
    assert fetched["templateId"] is None
    assert fetched["isTemplate"] is False
    assert fetched["draftRevision"] == 1
