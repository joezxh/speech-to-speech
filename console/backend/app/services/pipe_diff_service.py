"""Diff two pipeline documents (spec 2026-11-28 §3.5 / §8).

Resolves `source`/`target` refs (either an inline document or a published
version number), then delegates the structural diff to the engine's
`diff_documents`. Hot-path marking is driven by the console's own settings
catalog (`front_setting_catalog.FIELD_CATALOG`, fields where `hot` is true),
because the engine has no notion of which console fields are hot-applicable —
keeping it a call argument avoids the engine importing console catalogs.
"""
from __future__ import annotations

from typing import Any

import yaml
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.repositories.cfg_version_repository import CfgVersionRepository
from app.services import validator_service


def diff(db: Session, profile: str, source: dict[str, Any], target: dict[str, Any]) -> dict[str, Any]:
    old = _resolve(db, profile, source)
    new = _resolve(db, profile, target)
    result = _call_diff(old, new, hot_paths=hot_paths(profile))
    # Guarantee the contract shape even if the engine returns a sparse payload.
    return {
        "nodes": list(result.get("nodes") or []),
        "params": list(result.get("params") or []),
        "requires_restart": bool(result.get("requires_restart", False)),
        "hot_applicable": list(result.get("hot_applicable") or []),
    }


def _resolve(db: Session, profile: str, ref: dict[str, Any]) -> dict[str, Any]:
    if "document" in ref and ref["document"] is not None:
        return _as_dict(ref["document"])
    if "version" in ref:
        row = CfgVersionRepository(db).get(profile, int(ref["version"]))
        if row is None or not row.yaml_text:
            raise ApiError(
                "version_not_found",
                f"pipeline version {ref['version']!r} not found for profile {profile!r}",
                404,
            )
        return _parse_yaml(row.yaml_text)
    raise ApiError(
        "invalid_parameter",
        "diff source/target must be {'document': {...}} or {'version': <int>}",
        400,
    )


def hot_paths(profile: str) -> set[str]:  # noqa: ARG001 - profile reserved for per-profile catalogs
    """Dotted `{node}.settings.{key}` paths the console knows are hot-applicable.

    The engine diff marks a setting change `effect: hot` only when its dotted
    path (e.g. `vad.settings.thresh`) is in this set. We derive it from the
    console catalog: a field's `group` is the trunk node id and its `key` is
    the setting key, so `catalogKey` `vad.thresh` maps to `vad.settings.thresh`.

    An unavailable catalog yields an empty set, which is the safe default:
    every change then reports `effect: startup` (more restarts, never a wrong
    hot apply).
    """
    try:
        from app.services.cfg_front_setting_catalog import FIELD_CATALOG
    except Exception:  # noqa: BLE001 - catalog absence must not break a diff
        return set()

    paths: set[str] = set()
    for field in FIELD_CATALOG:
        if not isinstance(field, dict):
            continue
        if field.get("hot"):
            group = field.get("group")
            key = field.get("key")
            if group and key:
                paths.add(f"{group}.settings.{key}")
    return paths


def _call_diff(old: dict[str, Any], new: dict[str, Any], *, hot_paths: set[str]) -> dict[str, Any]:
    """Import and call the engine diff, recovering the import path first."""
    try:
        from speech_to_speech.pipeline.spec.diff import diff_documents
    except ImportError:
        validator_service._ensure_runtime_importable()
        try:
            from speech_to_speech.pipeline.spec.diff import diff_documents
        except Exception as exc:  # noqa: BLE001
            raise ApiError("engine_unavailable", f"structural diff not available: {exc}", 503) from exc
    except Exception as exc:  # noqa: BLE001
        raise ApiError("engine_unavailable", f"structural diff not available: {exc}", 503) from exc

    try:
        return diff_documents(old, new, hot_paths=hot_paths)
    except ApiError:
        raise
    except Exception as exc:  # noqa: BLE001 - a diff bug must not 500 the console
        raise ApiError("engine_unavailable", f"structural diff failed: {exc}", 503) from exc


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _parse_yaml(text: str) -> dict[str, Any]:
    data = yaml.safe_load(text)
    return data if isinstance(data, dict) else {}
