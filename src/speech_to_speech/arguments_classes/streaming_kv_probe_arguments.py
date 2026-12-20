"""Global arguments for the DuplexKit streaming-KV probe integration (W0/W3).

All switches are **default-off / read-only Phase-1**: registering this
dataclass never changes pipeline behavior unless
``--enable_streaming_kv_probe`` (or the YAML/env equivalent) is explicitly
enabled. Field metadata follows the repository-wide
``help / hot_reloadable / apply_target / scope / ui_hints`` convention (see
``chat_completions_language_model_arguments.py``); these are process-global
settings, so ``scope="global"`` and ``apply_target="handler"`` (the KV probe
manager is the runtime target).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

__all__ = ["StreamingKVProbeArguments", "KV_PROBE_FIELD_NAMES", "kv_probe_default_config"]


def _meta(help_text: str, *, widget: str = "input", advanced: bool = True) -> dict[str, Any]:
    # Every field is hot-reloadable through PATCH /internal/kv-probe/config and
    # applies to the process-global KVProbeManager ("handler" target family).
    return {
        "help": help_text,
        "hot_reloadable": True,
        "apply_target": "handler",
        "scope": "global",
        "ui_hints": {"widget": widget, "advanced": advanced},
    }


@dataclass
class StreamingKVProbeArguments:
    """CLI/YAML/env options for the DuplexKit KV probe bridge and LCP stats."""

    enable_streaming_kv_probe: bool = field(
        default=False,
        metadata=_meta(
            "Enable the read-only DuplexKit streaming-KV probe observer "
            "(default off; no queue, response or turn-control changes in Phase 1).",
            widget="toggle",
            advanced=False,
        ),
    )
    kv_probe_bridge_url: str = field(
        default="http://127.0.0.1:8080",
        metadata=_meta(
            "Base URL of the DuplexKit streaming_kv_server (routes under /v1/duplex/*). "
            "Environment override: DUPLEX_KV_BRIDGE_URL.",
            widget="input",
            advanced=False,
        ),
    )
    kv_probe_bridge_timeout_ms: int = field(
        default=1500,
        metadata=_meta("HTTP connect/read timeout budget in milliseconds for bridge calls."),
    )
    kv_probe_throttle_ms: int = field(
        default=240,
        metadata=_meta(
            "Minimum gap between partial-probe bridge calls per session; closer "
            "hypotheses are dropped (latest text retained as pending)."
        ),
    )
    kv_probe_min_interval_ms: int = field(
        default=120,
        metadata=_meta("Hard minimum interval floor between outbound probe calls per session."),
    )
    kv_probe_enable_audio: bool = field(
        default=False,
        metadata=_meta(
            "Aggregate and forward raw PCM frames to the bridge (default off; "
            "text-only probes are used unless enabled).",
            widget="toggle",
        ),
    )
    kv_probe_overlap_enabled: bool = field(
        default=False,
        metadata=_meta("Enable overlap-speech probe endpoints (/v1/duplex/overlap/*)."),
    )
    kv_probe_controls_turn: bool = field(
        default=False,
        metadata=_meta(
            "Reserved for Phase 2: allow bridge decisions to drive turn control. "
            "Ignored by the Phase-1 read-only manager; snapshot reports "
            "controls_turn_active=false.",
            widget="toggle",
        ),
    )
    kv_probe_prefetch_hint: bool = field(
        default=False,
        metadata=_meta("Reserved: emit prefetch-first-clause hints from probe decisions."),
    )
    kv_lcp_enabled: bool = field(
        default=True,
        metadata=_meta("Compute LCP token-prefix reuse statistics for revised hypotheses."),
    )
    kv_lcp_suffix_only: bool = field(
        default=False,
        metadata=_meta(
            "Reserved experiment: only send the changed suffix to the LLM proxy. "
            "Never applied unless true AND the host matches kv_lcp_allowed_hosts."
        ),
    )
    kv_lcp_allowed_hosts: str = field(
        default="",
        metadata=_meta(
            "Comma-separated host allowlist for suffix-only proxy rewriting "
            "(empty = no host is allowed)."
        ),
    )
    kv_backchannel_threshold: float = field(
        default=0.92,
        metadata=_meta("Probability threshold for surfacing a backchannel candidate decision."),
    )
    kv_probe_ring_size: int = field(
        default=1000,
        metadata=_meta("Capacity of the process-global bounded probe event ring."),
    )


# Single source of truth for the flat whitelist consumed by the manager and
# the internal PATCH endpoint.
KV_PROBE_FIELD_NAMES: frozenset[str] = frozenset(
    field.name for field in StreamingKVProbeArguments.__dataclass_fields__.values()
)


def kv_probe_default_config() -> dict[str, Any]:
    """Return a fresh flat dict of all KV probe defaults (JSON-safe)."""
    return {name: getattr(StreamingKVProbeArguments(), name) for name in KV_PROBE_FIELD_NAMES}
