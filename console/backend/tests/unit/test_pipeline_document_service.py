"""Unit tests for pipeline_document_service (M3 Task C).

The services instantiate repositories with a `db` session and call into the
engine; we monkeypatch both seams so these tests need neither a database nor
an importable `speech_to_speech` package.
"""
from __future__ import annotations

import copy
from pathlib import Path

import pytest

from app.core.errors import ApiError
from app.services import pipe_document_service as pds


class _FakeVersion:
    def __init__(self, version: int, yaml_text: str) -> None:
        self.version = version
        self.yaml_text = yaml_text


class _FakeVersionRepo:
    live = None

    def __init__(self, db: object) -> None:
        self.db = db

    def latest_live(self, profile: str, *, exclude: int | None = None):
        return self.live


class _FakeDraftRepo:
    draft = None

    def __init__(self, db: object) -> None:
        self.db = db

    def get(self, profile: str):
        return self.draft


def test_base_document_parses_live_yaml_text(monkeypatch):
    repo = _FakeVersionRepo(None)
    repo.live = _FakeVersion(3, "schema_version: 2\nnodes: {}\n")
    monkeypatch.setattr(pds, "CfgVersionRepository", lambda db: repo)

    doc = pds.base_document(None, "default")

    assert doc["schema_version"] == 2
    assert "nodes" in doc


def test_base_document_falls_back_to_empty_when_no_live_and_missing_file(monkeypatch):
    monkeypatch.setattr(pds, "CfgVersionRepository", lambda db: _FakeVersionRepo(None))
    monkeypatch.setattr(pds, "_config_path", lambda profile: Path("/nonexistent/does-not-exist.yaml"))

    assert pds.base_document(None, "default") == {}


def test_base_version_returns_zero_when_no_live(monkeypatch):
    monkeypatch.setattr(pds, "CfgVersionRepository", lambda db: _FakeVersionRepo(None))

    assert pds.base_version(None, "default") == 0


def test_base_version_returns_live_version(monkeypatch):
    repo = _FakeVersionRepo(None)
    repo.live = _FakeVersion(7, "x: 1\n")
    monkeypatch.setattr(pds, "CfgVersionRepository", lambda db: repo)

    assert pds.base_version(None, "default") == 7


def test_normalize_document_preserves_insertion_order_and_deep_copies():
    doc: dict = {"b": 1, "a": {"y": 2, "x": 3}}
    out = pds.normalize_document(doc)

    # dump_yaml renders with sort_keys=False, so order must be preserved.
    assert list(out) == ["b", "a"]
    assert list(out["a"]) == ["y", "x"]

    out["a"]["x"] = 99
    assert doc["a"]["x"] == 3  # deep copy: mutating the copy leaves the original intact


def test_read_or_init_returns_draft_when_present(monkeypatch):
    repo = _FakeDraftRepo(None)
    repo.draft = type("Draft", (), {"document": {"schema_version": 2}})()
    monkeypatch.setattr(pds, "PipeDraftRepository", lambda db: repo)

    doc, from_draft = pds.read_or_init(None, "default")

    assert doc == {"schema_version": 2}
    assert from_draft is True


def test_read_or_init_returns_base_when_no_draft(monkeypatch):
    monkeypatch.setattr(pds, "PipeDraftRepository", lambda db: _FakeDraftRepo(None))
    monkeypatch.setattr(pds, "base_document", lambda db, profile: {"schema_version": 1})

    doc, from_draft = pds.read_or_init(None, "default")

    assert doc == {"schema_version": 1}
    assert from_draft is False


def test_upgrade_preview_v2_is_a_noop(monkeypatch):
    monkeypatch.setattr(pds, "base_document", lambda db, profile: {"schema_version": 2, "nodes": {}})
    calls: dict = {}
    monkeypatch.setattr(pds, "_call_lift", lambda doc: calls.setdefault("hit", True) or ({}, []))

    result = pds.upgrade_preview(None, "default")

    assert calls == {}  # engine lift never invoked for v2
    assert result["changes"] == []
    assert result["document"]["schema_version"] == 2


def test_upgrade_preview_v1_invokes_lift_and_serializes_changes(monkeypatch):
    monkeypatch.setattr(pds, "base_document", lambda db, profile: {"schema_version": 1, "llm": {"model": "x"}})

    def fake_lift(doc):
        return ({"schema_version": 2, "nodes": {}}, [{"type": "move", "path": "llm", "from": "llm"}])

    monkeypatch.setattr(pds, "_call_lift", fake_lift)

    result = pds.upgrade_preview(None, "default")

    assert result["document"]["schema_version"] == 2
    assert result["changes"] == [{"type": "move", "path": "llm", "from": "llm"}]


def test_upgrade_preview_lift_change_objects_are_serialized(monkeypatch):
    monkeypatch.setattr(pds, "base_document", lambda db, profile: {"schema_version": 1})

    class _Change:
        def __init__(self):
            self.type = "set"
            self.path = "a.b"

    monkeypatch.setattr(pds, "_call_lift", lambda doc: ({}, [_Change()]))

    result = pds.upgrade_preview(None, "default")

    assert result["changes"] == [{"type": "set", "path": "a.b"}]


def test_upgrade_preview_engine_unavailable_raises_503(monkeypatch):
    monkeypatch.setattr(pds, "base_document", lambda db, profile: {"schema_version": 1})

    def boom(doc):
        raise ApiError("engine_unavailable", "lift module missing", 503)

    monkeypatch.setattr(pds, "_call_lift", boom)

    with pytest.raises(ApiError) as exc_info:
        pds.upgrade_preview(None, "default")

    assert exc_info.value.status == 503
    assert exc_info.value.code == "engine_unavailable"


def test_upgrade_preview_does_not_mutate_base_document(monkeypatch):
    base = {"schema_version": 1, "llm": {"model": "x"}}
    monkeypatch.setattr(pds, "base_document", lambda db, profile: base)
    monkeypatch.setattr(pds, "_call_lift", lambda doc: ({"schema_version": 2, "nodes": {}}, []))

    pds.upgrade_preview(None, "default")

    assert base["llm"]["model"] == "x"  # base untouched
    assert copy.deepcopy(base) == {"schema_version": 1, "llm": {"model": "x"}}
