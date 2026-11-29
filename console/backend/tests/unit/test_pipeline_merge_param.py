"""Unit tests for the R4 dual-draft merge (M3 Task F).

`merge_param_draft` writes the merged `pipeline_draft` and drops the
`param_draft` in one transaction; we drive it with a fake session so the
atomicity contract is exercised without a real database.
"""
from __future__ import annotations

import pytest

from app.services import pipeline_document_service as pds


class _FakeSession:
    def __init__(self, existing_pipeline_draft=None):
        self.existing = existing_pipeline_draft
        self.added = []
        self.deleted = []
        self.committed = False
        self.rolled_back = False

    def scalar(self, stmt):
        return self.existing

    def add(self, obj):
        self.added.append(obj)

    def delete(self, obj):
        self.deleted.append(obj)

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def refresh(self, obj):
        return obj


class _ParamDraft:
    def __init__(self, patch, base_version=0, profile="prod", updated_by="alice"):
        self.profile = profile
        self.base_version = base_version
        self.patch = patch
        self.updated_by = updated_by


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


# ── merge_param_draft ──────────────────────────────────────────────────


def test_merge_param_no_draft_returns_merged_false(monkeypatch):
    class _Repo:
        def __init__(self, db):
            pass

        def get(self, profile):
            return None

    monkeypatch.setattr(pds, "DraftRepository", _Repo)
    result = pds.merge_param_draft(_FakeSession(), "prod", actor="alice")
    assert result["merged"] is False
    assert result["reason"] == "no_param_draft"


def test_merge_param_writes_pipeline_draft_and_drops_param(monkeypatch):
    param = _ParamDraft({"vad.min_silence_ms": 900})

    class _Repo:
        def __init__(self, db):
            pass

        def get(self, profile):
            return param

    monkeypatch.setattr(pds, "DraftRepository", _Repo)
    monkeypatch.setattr(pds, "base_version", lambda db, profile: 3)
    monkeypatch.setattr(pds, "base_document", lambda db, profile: {"schema_version": 1, "vad": {"min_silence_ms": 500}})

    db = _FakeSession()
    result = pds.merge_param_draft(db, "prod", actor="alice")

    assert result["merged"] is True
    assert db.committed is True
    assert len(db.added) == 1  # the new PipelineDraft
    assert param in db.deleted  # param_draft dropped in the same txn
    added = db.added[0]
    assert added.profile == "prod"
    assert added.base_version == 3
    assert added.revision == 1
    assert added.document["vad"]["min_silence_ms"] == 900  # patch merged into baseline
    assert result["draftRevision"] == 1


def test_merge_param_replaces_existing_pipeline_draft(monkeypatch):
    param = _ParamDraft({"llm.model": "new"})

    class _Repo:
        def __init__(self, db):
            pass

        def get(self, profile):
            return param

    class _Existing:
        profile = "prod"

    existing = _Existing()
    monkeypatch.setattr(pds, "DraftRepository", _Repo)
    monkeypatch.setattr(pds, "base_version", lambda db, profile: 0)
    monkeypatch.setattr(pds, "base_document", lambda db, profile: {"schema_version": 2, "nodes": {}})

    db = _FakeSession(existing_pipeline_draft=existing)
    result = pds.merge_param_draft(db, "prod")

    assert result["merged"] is True
    assert existing in db.deleted  # stale pipeline_draft removed before insert
    assert param in db.deleted  # param_draft also dropped in the same txn
    assert any(a.profile == "prod" for a in db.added)


def test_merge_param_rolls_back_on_commit_failure(monkeypatch):
    param = _ParamDraft({"llm.model": "new"})

    class _Repo:
        def __init__(self, db):
            pass

        def get(self, profile):
            return param

    class _BoomSession(_FakeSession):
        def commit(self):
            raise RuntimeError("db down")

    monkeypatch.setattr(pds, "DraftRepository", _Repo)
    monkeypatch.setattr(pds, "base_version", lambda db, profile: 0)
    monkeypatch.setattr(pds, "base_document", lambda db, profile: {})

    db = _BoomSession()
    with pytest.raises(RuntimeError):
        pds.merge_param_draft(db, "prod")
    assert db.rolled_back is True
