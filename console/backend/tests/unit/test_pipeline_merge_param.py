"""Unit tests for the R4 draft merge (M3 Task F).

After the 2026-11-29 schema merge the flat patch and the v2 document share one
`pipe_draft` row: `merge_pipe_draft` folds the patch into the document and
clears the patch on the same row in one transaction. We drive it with a fake
repository/session so the atomicity contract is exercised without a DB.
"""
from __future__ import annotations

import pytest

from app.services import pipe_document_service as pds


class _FakeSession:
    def __init__(self) -> None:
        self.committed = False
        self.rolled_back = False

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def refresh(self, obj):
        return obj


class _Row:
    def __init__(self, patch, base_version=0, profile="prod", updated_by="alice"):
        self.profile = profile
        self.base_version = base_version
        self.patch = patch
        self.updated_by = updated_by
        self.revision = 3
        self.schema_version = 1
        self.document = {"schema_version": 1}


class _Repo:
    def __init__(self, row=None) -> None:
        self.row = row

    def get(self, profile):
        return self.row


# ── _apply_patch (pure) ────────────────────────────────────────────────


def test_apply_patch_sets_nested_dotted_path():
    doc = {"vad": {"min_silence_ms": 500}}
    out = pds._apply_patch(doc, {"vad.min_silence_ms": 900})
    assert out["vad"]["min_silence_ms"] == 900


def test_apply_patch_creates_intermediate_dicts():
    out = pds._apply_patch({}, {"nodes.llm.settings.model": "x"})
    assert out == {"nodes": {"llm": {"settings": {"model": "x"}}}}


def test_apply_patch_does_not_mutate_input():
    doc = {"vad": {"min_silence_ms": 500}}
    pds._apply_patch(doc, {"vad.min_silence_ms": 900})
    assert doc["vad"]["min_silence_ms"] == 500


def test_apply_patch_overwrites_non_dict_branch_with_dict():
    out = pds._apply_patch({"vad": 1}, {"vad.thresh": 0.5})
    assert out["vad"] == {"thresh": 0.5}


# ── merge_pipe_draft ──────────────────────────────────────────────────


def test_merge_no_draft_returns_merged_false(monkeypatch):
    monkeypatch.setattr(pds, "PipeDraftRepository", lambda db: _Repo(None))
    result = pds.merge_pipe_draft(_FakeSession(), "prod", actor="alice")
    assert result["merged"] is False
    assert result["reason"] == "no_param_draft"


def test_merge_empty_patch_returns_merged_false(monkeypatch):
    monkeypatch.setattr(pds, "PipeDraftRepository", lambda db: _Repo(_Row({})))
    result = pds.merge_pipe_draft(_FakeSession(), "prod")
    assert result["merged"] is False
    assert result["reason"] == "no_param_draft"


def test_merge_folds_patch_and_clears_it_on_same_row(monkeypatch):
    row = _Row({"vad.min_silence_ms": 900})
    monkeypatch.setattr(pds, "PipeDraftRepository", lambda db: _Repo(row))
    monkeypatch.setattr(pds, "base_version", lambda db, profile: 3)
    monkeypatch.setattr(pds, "base_document", lambda db, profile: {"schema_version": 1, "vad": {"min_silence_ms": 500}})

    db = _FakeSession()
    result = pds.merge_pipe_draft(db, "prod", actor="alice")

    assert result["merged"] is True
    assert db.committed is True
    assert row.patch == {}  # patch cleared on the same row
    assert row.base_version == 3
    assert row.revision == 1
    assert row.document["vad"]["min_silence_ms"] == 900
    assert result["draftRevision"] == 1


def test_merge_rolls_back_on_commit_failure(monkeypatch):
    row = _Row({"llm.model": "new"})

    class _BoomSession(_FakeSession):
        def commit(self):
            raise RuntimeError("db down")

    monkeypatch.setattr(pds, "PipeDraftRepository", lambda db: _Repo(row))
    monkeypatch.setattr(pds, "base_version", lambda db, profile: 0)
    monkeypatch.setattr(pds, "base_document", lambda db, profile: {})

    db = _BoomSession()
    with pytest.raises(RuntimeError):
        pds.merge_pipe_draft(db, "prod")
    assert db.rolled_back is True
