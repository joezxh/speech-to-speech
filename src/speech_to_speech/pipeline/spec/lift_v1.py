"""v1 -> v2 document upgrade (M1 Task E, R10).

Design authority: docs/superpowers/specs/2026-11-28-pipeline-editor-console-design.md §3.3.

``lift_v1_to_v2(document)`` returns ``(lifted_document, changes)``: a v2 document plus
a list of ``LiftChange`` describing what was added/moved/renamed, so the console can
render an upgrade preview (§3.3) rather than silently transforming the file.

Rules:
- A document that already declares ``nodes:`` is treated as already-v2 and returned
  unchanged (changes empty).
- Migrated option keys (``MIGRATED_OPTIONS``) are moved out of ``options`` into
  ``nodes`` (visemes -> lipsync; diarization_* -> speaker_diarization).
- R10: every block key must match the node_id regex. Non-compliant keys get a
  ``rename_block`` preview with a suggested id, and every ``pipelines.*.stages``
  reference to the old key is rewritten to the new one — no silent crash.

The function is pure: it never mutates the input.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Mapping

from .document import MIGRATED_OPTIONS, NODE_ID_RE


@dataclass(frozen=True)
class LiftChange:
    """One upgrade transformation, for the upgrade preview (§3.3)."""

    kind: str  # add_node | move_option | rename_block
    path: tuple[Any, ...]
    detail: str


def suggest_node_id(bad: str) -> str:
    """Return a node-id-regex-compliant suggestion for a non-compliant id (R10)."""
    if not isinstance(bad, str) or bad == "":
        return "node"
    name = bad
    if not name[0].isalpha():
        name = "n_" + name
    name = "".join(c if (c.isalnum() or c in ("_", "-")) else "_" for c in name)
    return name[:64]


def _unique(name: str, taken: set[str]) -> str:
    if name not in taken:
        return name
    i = 2
    while f"{name}_{i}" in taken:
        i += 1
    return f"{name}_{i}"


def _collect_options(document: Mapping[str, Any]) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for pipe in (document.get("pipelines", {}) or {}).values():
        opts = pipe.get("options") if isinstance(pipe, Mapping) else None
        if isinstance(opts, Mapping):
            merged.update(opts)
    top = document.get("options")
    if isinstance(top, Mapping):
        merged.update(top)
    return merged


def _migrate_visemes(out: dict[str, Any], options: Mapping[str, Any], changes: list[LiftChange]) -> None:
    present = {k: options[k] for k in ("enable_visemes", "stv_model_name", "stv_device") if k in options}
    if not present:
        return
    settings: dict[str, Any] = {}
    if "stv_model_name" in present:
        settings["model"] = present["stv_model_name"]
    if "stv_device" in present:
        settings["device"] = present["stv_device"]
    out.setdefault("nodes", {})["visemes"] = {
        "type": "lipsync",
        "enabled": present.get("enable_visemes", True),
        "attach": {"node": "tts", "point": "inline_post"},
        "settings": settings,
    }
    changes.append(LiftChange("add_node", ("nodes", "visemes"), "visemes"))


def _migrate_diarization(out: dict[str, Any], options: Mapping[str, Any], changes: list[LiftChange]) -> None:
    keys = (
        "diarization",
        "diarization_model_name",
        "diarization_revision",
        "diarization_device",
        "diarization_dtype",
        "diarization_streaming_mode",
        "diarization_threshold",
    )
    present = {k: options[k] for k in keys if k in options}
    if not present:
        return
    mapping = {
        "diarization_model_name": "model",
        "diarization_revision": "revision",
        "diarization_device": "device",
        "diarization_dtype": "dtype",
        "diarization_streaming_mode": "streaming_mode",
        "diarization_threshold": "threshold",
    }
    settings = {mapping[k]: v for k, v in present.items() if k in mapping}
    out.setdefault("nodes", {})["diarization"] = {
        "type": "speaker_diarization",
        "attach": {"node": "vad", "point": "post"},
        "on_failure": "skip",
        "settings": settings,
    }
    changes.append(LiftChange("add_node", ("nodes", "diarization"), "diarization"))


def _strip_migrated_options(out: dict[str, Any]) -> None:
    for pipe in (out.get("pipelines", {}) or {}).values():
        opts = pipe.get("options") if isinstance(pipe, Mapping) else None
        if isinstance(opts, dict):
            for key in [k for k in opts if k in MIGRATED_OPTIONS]:
                del opts[key]
    top = out.get("options")
    if isinstance(top, dict):
        for key in [k for k in top if k in MIGRATED_OPTIONS]:
            del top[key]


def _rename_noncompliant_blocks(out: dict[str, Any], changes: list[LiftChange]) -> None:
    blocks = out.get("blocks")
    if not isinstance(blocks, dict):
        return
    taken: set[str] = set(blocks) | set(out.get("nodes", {}) or {})
    rename_map: dict[str, str] = {}
    new_blocks: dict[str, Any] = {}
    for key, value in blocks.items():
        if NODE_ID_RE.fullmatch(key):
            new_blocks[key] = value
            continue
        new_key = _unique(suggest_node_id(key), taken)
        taken.add(new_key)
        rename_map[key] = new_key
        new_blocks[new_key] = value
        changes.append(LiftChange("rename_block", ("blocks",), f"{key} -> {new_key}"))
    out["blocks"] = new_blocks
    if rename_map:
        for pipe in (out.get("pipelines", {}) or {}).values():
            stages = pipe.get("stages") if isinstance(pipe, Mapping) else None
            if isinstance(stages, dict):
                for stage_key, ref in list(stages.items()):
                    if ref in rename_map:
                        stages[stage_key] = rename_map[ref]


def lift_v1_to_v2(document: Mapping[str, Any]) -> tuple[dict[str, Any], list[LiftChange]]:
    """Upgrade a v1 document to v2; never mutate the input."""
    if document.get("nodes"):
        return copy.deepcopy(dict(document)), []
    out: dict[str, Any] = copy.deepcopy(dict(document))
    changes: list[LiftChange] = []
    options = _collect_options(document)
    _migrate_visemes(out, options, changes)
    _migrate_diarization(out, options, changes)
    _strip_migrated_options(out)
    _rename_noncompliant_blocks(out, changes)
    return out, changes
