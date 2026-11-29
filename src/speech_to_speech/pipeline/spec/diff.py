"""Structural diff between two v2 pipeline documents (M3).

Pure module: no I/O, no imports of runtime/handler code. Consumed by the
console backend to drive the publish preflight diff and the hot-applicable
preview.

- Node additions / removals, ``backend`` swaps and ``enabled`` flips are
  always ``startup`` — they change which handlers are instantiated or how
  the graph is wired.
- Setting value changes default to ``startup`` unless their dotted path is
  in the ``hot_paths`` set supplied by the caller. The console derives that
  set from its settings catalog's ``effect`` metadata; keeping it a call
  argument avoids the engine importing console catalogs.
- Documents without a ``nodes`` mapping (v1) yield an empty structural diff
  — v1→v2 changes are surfaced separately via ``lift_v1_to_v2`` preview.
"""

from __future__ import annotations

from collections.abc import Mapping

# Node-level structural fields whose change always requires a restart.
_NODE_STARTUP_FIELDS = ("type", "backend", "enabled")
_COPY_ON_ADD = ("type", "backend", "enabled")
_MISSING = object()


def diff_documents(
    old: Mapping[str, object],
    new: Mapping[str, object],
    *,
    hot_paths: set[str] | frozenset[str] | None = None,
) -> dict:
    hot = frozenset(hot_paths or ())
    old_nodes = _as_dict(old.get("nodes") if isinstance(old, Mapping) else None)
    new_nodes = _as_dict(new.get("nodes") if isinstance(new, Mapping) else None)

    nodes: list[dict] = []
    params: list[dict] = []
    requires_restart = False
    hot_applicable: list[str] = []

    for node_id in sorted(set(old_nodes) | set(new_nodes)):
        in_old = node_id in old_nodes
        in_new = node_id in new_nodes

        if in_old and not in_new:
            nodes.append({"id": node_id, "change": "removed", "effect": "startup"})
            requires_restart = True
            continue

        if in_new and not in_old:
            entry: dict = {"id": node_id, "change": "added", "effect": "startup"}
            new_n = _as_dict(new_nodes[node_id])
            for field in _COPY_ON_ADD:
                if field in new_n:
                    entry[field] = new_n[field]
            nodes.append(entry)
            requires_restart = True
            continue

        old_n = _as_dict(old_nodes[node_id])
        new_n = _as_dict(new_nodes[node_id])
        node_entry: dict | None = None
        for field in _NODE_STARTUP_FIELDS:
            if (field in old_n or field in new_n) and old_n.get(field) != new_n.get(field):
                node_entry = node_entry or {"id": node_id, "change": "modified"}
                node_entry[field] = {"old": old_n.get(field), "new": new_n.get(field)}
        if node_entry is not None:
            node_entry["effect"] = "startup"
            nodes.append(node_entry)
            requires_restart = True

        for change in _diff_values(
            _as_dict(old_n.get("settings")),
            _as_dict(new_n.get("settings")),
            prefix=f"{node_id}.settings",
        ):
            path = change["path"]
            effect = "hot" if path in hot else "startup"
            params.append({"path": path, "old": change["old"], "new": change["new"], "effect": effect})
            if effect == "hot":
                hot_applicable.append(path)
            else:
                requires_restart = True

    return {
        "nodes": nodes,
        "params": params,
        "requires_restart": requires_restart,
        "hot_applicable": sorted(hot_applicable),
    }


def _as_dict(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _diff_values(old: Mapping, new: Mapping, prefix: str) -> list[dict]:
    """Recursively diff two mappings; yield ``{path, old, new}`` for leaf changes.

    A key missing on one side is reported with that side as ``None``; nested
    mappings are descended into so the path is fully dotted.
    """
    changes: list[dict] = []
    for key in sorted(set(old) | set(new)):
        path = f"{prefix}.{key}" if prefix else str(key)
        ov = old.get(key, _MISSING)
        nv = new.get(key, _MISSING)
        if ov is _MISSING or nv is _MISSING:
            changes.append(
                {"path": path, "old": None if ov is _MISSING else ov, "new": None if nv is _MISSING else nv}
            )
        elif isinstance(ov, Mapping) and isinstance(nv, Mapping):
            changes.extend(_diff_values(ov, nv, path))
        elif ov != nv:
            changes.append({"path": path, "old": ov, "new": nv})
    return changes
