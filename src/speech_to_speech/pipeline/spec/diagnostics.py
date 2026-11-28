"""Structured pipeline diagnostics (M1 Task D).

Design authority: docs/superpowers/specs/2026-11-28-pipeline-editor-console-design.md §3.4.

``collect_diagnostics(document)`` is a *pure* function: it takes a plain mapping (a v2
document, or any dict with a ``nodes:`` map) and returns a list of ``Diagnostic``. It
never raises and never reads environment values or starts resources. The engine's
``validate_config`` keeps its existing exception signature by raising the first
error-level diagnostic; the console (M2 ``/internal/validate``) consumes the full list.

M1 covers the node-contract codes driven by ``NODE_REGISTRY`` plus ``OPTIONS_KEY_MOVED``
and a mirror of ``config._check_composition``'s backend mutual-exclusion rules
(``COMPOSITION_*``). The runtime-only codes (``NODE_SR_MISMATCH``, ``ENV_MISSING``,
``PLATFORM_LIVE_TRANSCRIPTION``, ``DEPENDENCY_MISSING``) need an assembled graph or
installed-package state and are filled in by M2.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

from speech_to_speech.pipeline.node_registry import NODE_REGISTRY, NodeSpec
from speech_to_speech.pipeline.spec.document import MIGRATED_OPTIONS

# Per-pipeline VRAM budget in GiB. Mirrors console/backend/app/services/validator_service.py
# (DEFAULT_PIPELINE_VRAM_GB = 4.6). Kept here as the engine-side source of truth for the
# non-blocking VRAM warning (§4.4); the console's publish-time 422 gate is separate code.
DEFAULT_PIPELINE_VRAM_GB = 4.6


@dataclass(frozen=True)
class Diagnostic:
    """One structured validation finding (§3.4)."""

    level: str  # "error" blocks publish; "warning" does not
    code: str
    path: tuple[Any, ...]
    message: str
    params: dict[str, Any] = field(default_factory=dict)


def _diag(
    level: str, code: str, path: tuple[Any, ...], message: str, **params: Any
) -> Diagnostic:
    return Diagnostic(level=level, code=code, path=tuple(path), message=message, params=params)


def _composition_diagnostics(
    document: Mapping[str, Any], registries: Mapping[str, Any] | None
) -> list[Diagnostic]:
    """Mirror of ``config._check_composition`` as pure Diagnostic output.

    Only invoked when ``registries`` (the loaded backend registries) are supplied;
    skipped otherwise so the console can validate a draft offline. These rules
    deliberately duplicate ``_check_composition`` rather than call it, because
    ``_check_composition`` writes into the stateful ``ConfigDocument`` error accumulator
    and raises at the end of ``validate_config`` — incompatible with a pure list return.
    """
    if registries is None:
        return []
    out: list[Diagnostic] = []
    for pipe_name, pipe in (document.get("pipelines", {}) or {}).items():
        stages = pipe.get("stages", {}) or {}
        options = pipe.get("options", {}) or {}
        llm_block = stages.get("llm")
        stt_block = stages.get("stt")
        if not isinstance(llm_block, str) or not isinstance(stt_block, str):
            continue
        blocks = document.get("blocks", {}) or {}
        llm_backend = (blocks.get(llm_block) or {}).get("backend")
        stt_backend = (blocks.get(stt_block) or {}).get("backend")
        llm_reg = registries.get("llm")
        if not llm_reg or llm_backend not in llm_reg:
            continue
        capabilities = llm_reg[llm_backend].capabilities
        bypass = stt_backend == "none"
        if bypass and not getattr(capabilities, "supports_audio_input", False):
            out.append(
                _diag(
                    "error",
                    "COMPOSITION_STT_BYPASS",
                    ("pipelines", pipe_name, "stages", "llm"),
                    "STT bypass requires an audio-input LLM backend.",
                )
            )
        diarization = options.get("diarization")
        model = options.get("diarization_model_name")
        active = bool(model) or diarization is True
        if active and bypass:
            out.append(
                _diag(
                    "error",
                    "COMPOSITION_DIARIZATION_NEEDS_STT",
                    ("pipelines", pipe_name, "options"),
                    "Speaker-aware conversation requires an STT backend.",
                )
            )
    return out


def _vram_diagnostics(document: Mapping[str, Any], registries: Mapping[str, Any] | None) -> list[Diagnostic]:
    """Sum selected backends' vram_mb; warn (non-blocking) if over budget (§4.4).

    Backends without a ``vram_mb`` estimate contribute 0, so this never produces a
    false positive for partially-filled catalogs. Skipped when ``registries`` is None
    (offline console draft validation) because backend specs cannot be resolved.
    """
    if registries is None:
        return []
    used_mb = 0
    for block in (document.get("blocks", {}) or {}).values():
        if not isinstance(block, Mapping):
            continue
        kind = block.get("kind")
        backend = block.get("backend")
        if not isinstance(kind, str) or not isinstance(backend, str):
            continue
        reg = registries.get(kind)
        if not isinstance(reg, Mapping):
            continue
        spec = reg.get(backend)
        vram = getattr(spec, "vram_mb", None)
        if isinstance(vram, (int, float)):
            used_mb += int(vram)
    budget_mb = DEFAULT_PIPELINE_VRAM_GB * 1024
    if used_mb > budget_mb:
        return [
            _diag(
                "warning",
                "VRAM_BUDGET_EXCEEDED",
                ("runtime",),
                f"selected backends need ~{used_mb} MiB, exceeding the "
                f"per-pipeline budget of ~{int(budget_mb)} MiB",
                used_mb=used_mb,
                budget_mb=int(budget_mb),
            )
        ]
    return []


def collect_diagnostics(
    document: Mapping[str, Any],
    node_registry: Mapping[str, NodeSpec] = NODE_REGISTRY,
    registries: Mapping[str, Any] | None = None,
) -> list[Diagnostic]:
    """Return all diagnostics for a v2 document (pure, no exceptions)."""
    out: list[Diagnostic] = []
    nodes = document.get("nodes", {}) or {}
    type_counts: dict[str, int] = {}

    for node_id, node in nodes.items():
        if not isinstance(node, Mapping):
            continue
        path: tuple[Any, ...] = ("nodes", node_id)
        node_type = node.get("type")
        spec = node_registry.get(node_type) if isinstance(node_type, str) else None
        if spec is None:
            out.append(
                _diag(
                    "error",
                    "NODE_UNKNOWN_TYPE",
                    path,
                    f"unknown node type {node_type!r}",
                    type=node_type,
                )
            )
            continue
        type_counts[node_type] = type_counts.get(node_type, 0) + 1

        attach = node.get("attach")
        if isinstance(attach, Mapping) and spec.anchors:
            pair = (attach.get("node"), attach.get("point"))
            if pair not in spec.anchors:
                out.append(
                    _diag(
                        "error",
                        "NODE_BAD_ANCHOR",
                        (*path, "attach"),
                        f"attach {pair!r} is not one of {sorted(spec.anchors)}",
                        attach=pair,
                        allowed=sorted(spec.anchors),
                    )
                )

        if spec.impl == "placeholder" and node.get("enabled", True):
            out.append(
                _diag(
                    "error",
                    "NODE_PLACEHOLDER_ENABLED",
                    path,
                    f"placeholder node type {node_type!r} cannot be enabled yet",
                    type=node_type,
                )
            )

        policy = node.get("on_failure")
        if policy is not None:
            allowed = spec.runtime_failure | spec.startup_failure
            if policy not in allowed:
                out.append(
                    _diag(
                        "error",
                        "NODE_BAD_FAILURE_POLICY",
                        (*path, "on_failure"),
                        f"{policy!r} is not an allowed failure policy for {node_type!r}",
                        policy=policy,
                        allowed=sorted(allowed),
                    )
                )
            # R2: fail_turn routes failure events through text_output_queue; a node
            # whose declared contexts lack it can never satisfy the contract.
            if policy == "fail_turn" and "text_output_queue" not in spec.contexts:
                out.append(
                    _diag(
                        "error",
                        "NODE_CONTEXT_UNAVAILABLE",
                        (*path, "on_failure"),
                        f"{node_type!r} declares fail_turn but lacks the text_output_queue context",
                        policy=policy,
                    )
                )

    for node_type, count in type_counts.items():
        spec = node_registry.get(node_type)
        if spec is not None and spec.singleton and count > 1:
            out.append(
                _diag(
                    "error",
                    "NODE_DUP_TYPE_SINGLETON",
                    ("nodes",),
                    f"singleton node type {node_type!r} is used {count} times",
                    type=node_type,
                    count=count,
                )
            )

    # OPTIONS_KEY_MOVED: migrated capabilities may only appear under nodes: now.
    for pipe_name, pipe in (document.get("pipelines", {}) or {}).items():
        options = pipe.get("options", {}) or {}
        for key in options:
            if key in MIGRATED_OPTIONS:
                out.append(
                    _diag(
                        "error",
                        "OPTIONS_KEY_MOVED",
                        ("pipelines", pipe_name, "options", key),
                        f"{key!r} moved to a node; remove it from options",
                        key=key,
                    )
                )
    top_options = document.get("options", {}) or {}
    for key in top_options:
        if key in MIGRATED_OPTIONS:
            out.append(
                _diag(
                    "error",
                    "OPTIONS_KEY_MOVED",
                    ("options", key),
                    f"{key!r} moved to a node; remove it from options",
                    key=key,
                )
            )

    out.extend(_composition_diagnostics(document, registries))
    out.extend(_vram_diagnostics(document, registries))
    return out
