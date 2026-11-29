"""Engine introspection primitives for M2 internal endpoints (spec §8.2).

Pure, testable functions backing ``POST /internal/validate``, ``GET /internal/catalog``
and ``GET /internal/graph``. Nothing here imports FastAPI or touches the running
pipeline; the route handlers in ``websocket_router.create_app`` are thin wrappers.

Design authority: docs/superpowers/specs/2026-11-28-pipeline-editor-console-design.md
§8.2 (engine internal endpoints), §3.4 (diagnostic codes), §14 (M2).
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any, Mapping

import yaml

from speech_to_speech import __version__ as _ENGINE_VERSION
from speech_to_speech.pipeline.node_registry import NODE_REGISTRY
from speech_to_speech.pipeline.spec.diagnostics import (
    DEFAULT_PIPELINE_VRAM_GB,
    Diagnostic,
    collect_diagnostics,
)

logger = logging.getLogger(__name__)

# Per-process boot identifier. Generated once at import; stable for the lifetime of
# the engine process so /graph consumers can tell a restart apart from a reconnect.
BOOT_ID: str = uuid.uuid4().hex

# Schema versions this engine can assemble. v1 is the legacy implicit-coupling layout;
# v2 is the explicit graph (spec §3.1). Both are accepted by /internal/validate.
SUPPORTED_SCHEMA: tuple[int, ...] = (1, 2)


def spec_hash(document: Mapping[str, Any]) -> str:
    """Stable content hash of a config document (spec §8.2 /graph).

    Key-order independent: two mappings with equal content hash equal. Used for the
    three-way spec_hash drift reconciliation in M5; M2 only emits it.
    """
    import hashlib

    canonical = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def serialize_diagnostics(diags: list[Diagnostic]) -> list[dict[str, Any]]:
    """Convert ``Diagnostic`` dataclasses to JSON-safe dicts (tuple path -> list)."""
    out: list[dict[str, Any]] = []
    for d in diags:
        raw = asdict(d)
        raw["path"] = list(raw.get("path", ()))
        out.append(raw)
    return out


def _metadata_registries() -> dict[str, Any]:
    """Loaded backend registries (kind -> {name -> BackendSpec}).

    Mirrors ``config._metadata()``'s last element. Wrapped defensively so a backend
    import failure in an exotic deploy degrades to an empty catalog instead of 500ing
    the read-only /catalog and /validate endpoints.
    """
    try:
        from speech_to_speech import config

        return config._metadata()[-1]  # type: ignore[no-any-return]
    except Exception:  # pragma: no cover - defensive
        logger.exception("introspection: failed to load backend registries")
        return {}


def _diag(level: str, code: str, message: str, path: tuple[Any, ...] = (), **params: Any) -> Diagnostic:
    return Diagnostic(level=level, code=code, path=tuple(path), message=message, params=params)


def validate_yaml(yaml_text: str, environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Validate a raw YAML config document and return the full diagnostic list.

    Unlike ``config.validate_config`` (which raises on the first error), this returns
    *all* findings: the structured ``collect_diagnostics`` output (node contracts,
    composition, VRAM) plus the first structural error from ``validate_config``
    captured as a ``CONFIGURATION_ERROR`` diagnostic. ``environ`` is accepted for
    forward compatibility (M3/M5 env-resolved checks) but is not used by the
    offline validation path here.

    Returns ``{"ok", "engine_version", "supported_schema", "diagnostics"}``; ``ok``
    is False when any ``error``-level diagnostic is present.
    """
    del environ  # offline validation does not resolve environment values (spec §8.2)

    try:
        parsed = yaml.safe_load(yaml_text)
    except yaml.YAMLError as exc:
        diags = [_diag("error", "INVALID_YAML", f"YAML parse error: {exc}")]
        return _validate_result(diags)

    if not isinstance(parsed, dict):
        diags = [_diag("error", "INVALID_YAML", "top-level document must be a mapping")]
        return _validate_result(diags)

    data: dict[str, Any] = parsed
    registries = _metadata_registries()
    diags = list(collect_diagnostics(data, registries=registries))

    # Capture the first structural error (validate_config is fail-fast) without
    # duplicating a message collect_diagnostics already emitted.
    try:
        from speech_to_speech.config import ConfigDocument, ConfigurationError, validate_config

        validate_config(ConfigDocument(path=Path("<internal>"), data=data))
    except ConfigurationError as exc:
        msg = str(exc)
        if not any(d.message == msg for d in diags):
            diags.append(_diag("error", "CONFIGURATION_ERROR", msg))
    except Exception as exc:  # pragma: no cover - defensive: never 500 the endpoint
        logger.exception("introspection: validate_config raised unexpectedly")
        diags.append(_diag("error", "CONFIGURATION_ERROR", f"unexpected validation error: {exc}"))

    return _validate_result(diags)


def _validate_result(diags: list[Diagnostic]) -> dict[str, Any]:
    return {
        "ok": all(d.level != "error" for d in diags),
        "engine_version": _ENGINE_VERSION,
        "supported_schema": list(SUPPORTED_SCHEMA),
        "diagnostics": serialize_diagnostics(diags),
    }


def build_catalog() -> dict[str, Any]:
    """Engine-declared catalog: node types, backends, and constraints (spec §8.2)."""
    node_types = [
        {
            "type": spec.type,
            "impl": spec.impl,
            "singleton": spec.singleton,
            "since": spec.since,
            "anchors": [list(a) for a in spec.anchors],
            "ports_in": list(spec.ports_in),
            "ports_out": list(spec.ports_out),
            "contexts": sorted(spec.contexts),
            "startup_failure": sorted(spec.startup_failure),
            "runtime_failure": sorted(spec.runtime_failure),
        }
        for spec in NODE_REGISTRY.values()
    ]

    backends: list[dict[str, Any]] = []
    for kind, reg in _metadata_registries().items():
        items = getattr(reg, "items", None)
        if not callable(items):
            continue
        for name, spec in reg.items():
            backends.append(
                {
                    "kind": kind,
                    "name": name,
                    "vram_mb": getattr(spec, "vram_mb", None),
                }
            )

    constraints = [
        {"kind": "vram_budget_gb", "value": DEFAULT_PIPELINE_VRAM_GB},
        {"kind": "supported_schema", "value": list(SUPPORTED_SCHEMA)},
    ]

    return {
        "engine_version": _ENGINE_VERSION,
        "node_types": node_types,
        "backends": backends,
        "constraints": constraints,
    }


# Fixed backbone order (spec §3.1): every assembled pipeline chains these four
# trunk stages. Trunk handler ``node_id`` equals the role/kind
# (s2s_pipeline._build_handlers sets ``handler.node_id = role``), so the
# declared-graph node id and the runtime handler id use the same key.
_TRUNK_ORDER = ("vad", "stt", "llm", "tts")


def _node_runtime_state(handler: Any) -> dict[str, Any]:
    """Extract JSON-safe runtime state from a handler (or None if not instantiated).

    All accessors are getattr-guarded so ``/graph`` degrades gracefully on handlers
    built before M0/M1 attributes existed.
    """
    if handler is None:
        return {"status": "not_instantiated"}
    return {
        "status": "instantiated",
        "degraded": bool(getattr(handler, "degraded", False)),
        "errors": int(getattr(handler, "node_error_count", 0)),
        "drops": int(getattr(handler, "drop_stale_count", 0)),
    }


def _runtime_index(pool: list[Any] | None) -> dict[str, Any]:
    """Map node_id -> first matching handler across all pool units."""
    index: dict[str, Any] = {}
    for unit in pool or []:
        for handler in getattr(unit, "handlers", []) or []:
            nid = getattr(handler, "node_id", None)
            if nid and nid not in index:
                index[nid] = handler
    return index


def build_graph(document: Mapping[str, Any], pool: list[Any] | None = None) -> dict[str, Any]:
    """Assemble the /internal/graph snapshot (spec §8.2).

    Merges the *declared* graph (trunk backbone + attach nodes from the v2/v1
    document) with *runtime* state harvested from the live handler pool. Nodes
    whose id has no matching runtime handler report ``status == "not_instantiated"``
    (e.g. a disabled attach node, or a name that does not match the handler's
    ``node_id``) — the console surfaces this as a publish-time warning in M4.
    """
    runtime = _runtime_index(pool)
    blocks = document.get("blocks", {}) or {}
    pipelines = document.get("pipelines", {}) or {}
    attach_nodes = document.get("nodes", {}) or {}

    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, str]] = []
    emitted_trunk: set[str] = set()

    for pipeline in pipelines.values():
        if not isinstance(pipeline, Mapping):
            continue
        stages = pipeline.get("stages", {}) or {}
        prev: str | None = None
        for kind in _TRUNK_ORDER:
            block_id = stages.get(kind)
            block = blocks.get(block_id, {}) if isinstance(block_id, str) and isinstance(blocks, Mapping) else {}
            backend = block.get("backend") if isinstance(block, Mapping) else None
            nid = kind
            if prev is not None:
                edges.append({"from": prev, "to": nid})
            if nid not in emitted_trunk:
                emitted_trunk.add(nid)
                nodes.append(
                    {
                        "id": nid,
                        "type": kind,
                        "impl": backend,
                        "backend": backend,
                        "enabled": True,
                        "state": _node_runtime_state(runtime.get(nid)),
                    }
                )
            prev = nid

    for nid, node_def in attach_nodes.items():
        if not isinstance(node_def, Mapping):
            continue
        ntype = node_def.get("type")
        spec = NODE_REGISTRY.get(ntype) if isinstance(ntype, str) else None
        nodes.append(
            {
                "id": nid,
                "type": ntype,
                "impl": getattr(spec, "impl", None) if spec is not None else None,
                "backend": None,
                "enabled": bool(node_def.get("enabled", True)),
                "state": _node_runtime_state(runtime.get(nid)),
            }
        )
        attach = node_def.get("attach")
        if isinstance(attach, Mapping):
            target = attach.get("node")
            if isinstance(target, str):
                # attach node injects into the backbone at ``target``.
                edges.append({"from": nid, "to": target})

    return {
        "spec_hash": spec_hash(document),
        "boot_id": BOOT_ID,
        "schema_version": document.get("schema_version", 1),
        "nodes": nodes,
        "edges": edges,
        "expected_divergence": False,
    }
