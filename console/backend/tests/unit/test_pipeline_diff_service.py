"""Unit tests for pipeline_diff_service (M3 Task C)."""
from __future__ import annotations

import pytest

from app.core.errors import ApiError
from app.services import pipe_diff_service as pds_diff


def test_diff_with_documents_invokes_engine_and_passes_hot_paths(monkeypatch):
    captured: dict = {}

    def fake_diff(old, new, *, hot_paths=None):
        captured.update(old=old, new=new, hot_paths=hot_paths)
        return {
            "nodes": [],
            "params": [{"path": "a.b", "effect": "hot"}],
            "requires_restart": False,
            "hot_applicable": ["a.b"],
        }

    monkeypatch.setattr(pds_diff, "_call_diff", fake_diff)
    monkeypatch.setattr(pds_diff, "hot_paths", lambda profile: {"a.b"})

    result = pds_diff.diff(None, "default", {"document": {"v": 1}}, {"document": {"v": 2}})

    assert captured["old"] == {"v": 1}
    assert captured["new"] == {"v": 2}
    assert captured["hot_paths"] == {"a.b"}
    assert result["requires_restart"] is False
    assert result["hot_applicable"] == ["a.b"]


def test_diff_rejects_ref_without_document(monkeypatch):
    monkeypatch.setattr(pds_diff, "hot_paths", lambda profile: set())

    with pytest.raises(ApiError) as exc_info:
        pds_diff.diff(None, "default", {}, {"document": {}})

    assert exc_info.value.status == 400
    assert exc_info.value.code == "invalid_parameter"


def test_diff_engine_unavailable_raises_503(monkeypatch):
    def boom(old, new, *, hot_paths=None):
        raise ApiError("engine_unavailable", "diff module missing", 503)

    monkeypatch.setattr(pds_diff, "_call_diff", boom)
    monkeypatch.setattr(pds_diff, "hot_paths", lambda profile: set())

    with pytest.raises(ApiError) as exc_info:
        pds_diff.diff(None, "default", {"document": {}}, {"document": {}})

    assert exc_info.value.status == 503


def test_diff_normalizes_engine_output_keys(monkeypatch):
    """A sparse engine result is padded to the full contract shape."""
    monkeypatch.setattr(
        pds_diff,
        "_call_diff",
        lambda old, new, *, hot_paths=None: {"nodes": [{"id": "x"}], "params": []},
    )
    monkeypatch.setattr(pds_diff, "hot_paths", lambda profile: set())

    result = pds_diff.diff(None, "default", {"document": {}}, {"document": {}})

    assert result == {
        "nodes": [{"id": "x"}],
        "params": [],
        "requires_restart": False,
        "hot_applicable": [],
    }
