"""Pipeline document lifecycle for the editor (spec 2026-11-28 §7 / §8).

Console-side glue around the engine's v2 document model:
- load the live (or on-disk) base document,
- canonicalize a draft document so it renders byte-stably,
- preview a v1 → v2 lift *without* writing to disk.

Nothing here mutates `v1` behavior: v1 documents are returned verbatim, never
silently lifted (spec §3.3 — a lift is a publish-time decision).
"""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.repositories.draft_repository import DraftRepository
from app.repositories.pipeline_draft_repository import PipelineDraftRepository
from app.repositories.version_repository import VersionRepository
from app.services import validator_service


def base_document(db: Session, profile: str) -> dict[str, Any]:
    """The currently-deployed document for `profile`, as a dict.

    Prefers the live `ParamVersion.yaml_text`; falls back to the on-disk
    config file when nothing has been published yet; returns `{}` only when
    neither exists.
    """
    live = VersionRepository(db).latest_live(profile)
    if live is not None and live.yaml_text:
        return _parse_yaml(live.yaml_text)
    path = _config_path(profile)
    if path.exists():
        return _parse_yaml(path.read_text(encoding="utf-8"))
    return {}


def base_version(db: Session, profile: str) -> int:
    """The live version number, or 0 when nothing is live.

    Used by the router to enforce `base_version_conflict`: a draft built
    against an older live version must not be published.
    """
    live = VersionRepository(db).latest_live(profile)
    return int(live.version) if live is not None else 0


def read_or_init(db: Session, profile: str) -> tuple[dict[str, Any], bool]:
    """Return `(document, from_draft)`.

    A stored draft wins; otherwise the base document is returned (and the
    caller treats it as the starting point for a fresh draft).
    """
    draft = PipelineDraftRepository(db).get(profile)
    if draft is not None:
        return draft.document, True
    return base_document(db, profile), False


def normalize_document(document: dict[str, Any]) -> dict[str, Any]:
    """A deep copy whose key order is preserved.

    `renderer_service.dump_yaml` renders with `sort_keys=False`, so rendered
    bytes are a function of insertion order. A plain deepcopy (no reordering)
    is therefore the canonical form that keeps a stored document byte-identical
    to what `publish_flow` will render. Keep this in lockstep with
    `renderer_service.dump_yaml`.
    """
    return copy.deepcopy(document)


def upgrade_preview(db: Session, profile: str) -> dict[str, Any]:
    """Preview a v1 → v2 lift for `profile` — never writes to disk.

    Returns `{"document": <v2 dict>, "changes": [...]}`. v2 documents pass
    through unchanged with an empty change list. If the engine lift module
    cannot be imported (console running without the engine on `sys.path`),
    raises `ApiError("engine_unavailable", ..., 503)`.
    """
    doc = base_document(db, profile)
    if int(doc.get("schema_version", 1)) >= 2:
        return {"document": normalize_document(doc), "changes": []}

    document, changes = _call_lift(doc)
    return {"document": document, "changes": [_change_to_dict(c) for c in changes]}


def _call_lift(doc: dict[str, Any]) -> tuple[dict[str, Any], list[Any]]:
    """Import and call the engine lift, recovering the import path first."""
    try:
        from speech_to_speech.pipeline.spec.lift_v1 import lift_v1_to_v2
    except ImportError:
        # Bare-checkout layout: make this checkout's `src/` importable and drop
        # any stale cached package (mirrors validator_service._ensure_runtime).
        validator_service._ensure_runtime_importable()
        try:
            from speech_to_speech.pipeline.spec.lift_v1 import lift_v1_to_v2
        except Exception as exc:  # noqa: BLE001 - degrade, don't crash the request
            raise ApiError("engine_unavailable", f"v1->v2 lift not available: {exc}", 503) from exc
    except Exception as exc:  # noqa: BLE001
        raise ApiError("engine_unavailable", f"v1->v2 lift not available: {exc}", 503) from exc

    try:
        return lift_v1_to_v2(doc)
    except ApiError:
        raise
    except Exception as exc:  # noqa: BLE001 - a lift bug must not 500 the console
        raise ApiError("engine_unavailable", f"v1->v2 lift failed: {exc}", 503) from exc


def _change_to_dict(change: Any) -> dict[str, Any]:
    if isinstance(change, dict):
        return change
    return dict(getattr(change, "__dict__", {}))


def _parse_yaml(text: str) -> dict[str, Any]:
    data = yaml.safe_load(text)
    return data if isinstance(data, dict) else {}


def _config_path(profile: str) -> Path:
    # Imported lazily: `app.config` touches env/settings at import time and
    # other services import it the same way.
    from app.config import console  # noqa: PLC0415

    return Path(console.param_config_dir) / f"{profile}.yaml"


def merge_param_draft(db: Session, profile: str, *, actor: str = "") -> dict[str, Any]:
    """Merge a pending param (patch) draft into the baseline document (R4).

    When the user opens the canvas with an uncommitted ParamsView patch, that
    patch must not silently disappear. This folds the patch's dotted paths into
    the baseline document, stores the result as a fresh `pipeline_draft`
    (revision 1, base_version = live), and drops the `param_draft` — all in a
    single transaction so a crash never leaves both drafts around. Returns
    `{"merged": False, "reason": "no_param_draft"}` when there is nothing to
    merge.
    """
    param_draft = DraftRepository(db).get(profile)
    if param_draft is None:
        return {"merged": False, "reason": "no_param_draft"}

    from app.models.pipeline_draft import PipelineDraft  # noqa: PLC0415

    live = base_version(db, profile)
    merged = _apply_patch(base_document(db, profile), param_draft.patch)
    schema_version = int(merged.get("schema_version", 1))

    try:
        existing = db.scalar(select(PipelineDraft).where(PipelineDraft.profile == profile))
        if existing is not None:
            db.delete(existing)
        row = PipelineDraft(
            profile=profile,
            base_version=live,
            revision=1,
            schema_version=schema_version,
            document=merged,
            updated_by=actor,
        )
        db.add(row)
        db.delete(param_draft)  # drop param_draft in the same transaction
        db.commit()
        db.refresh(row)
    except Exception:
        db.rollback()
        raise

    return {
        "merged": True,
        "document": row.document,
        "baseVersion": row.base_version,
        "draftRevision": row.revision,
    }


def _apply_patch(document: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """Deep-set each dotted `patch` key into a deep copy of `document`.

    `"a.b.c": v` walks/creates intermediate dicts and sets the leaf. A
    non-dict intermediate is replaced with a dict (a stored patch always wins).
    Pure: the input is never mutated.
    """
    out: dict[str, Any] = copy.deepcopy(document)
    for dotted, value in (patch or {}).items():
        parts = str(dotted).split(".")
        node = out
        for part in parts[:-1]:
            child = node.get(part)
            if not isinstance(child, dict):
                child = {}
                node[part] = child
            node = child
        node[parts[-1]] = value
    return out
