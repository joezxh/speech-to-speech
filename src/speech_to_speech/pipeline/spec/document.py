"""PipelineSpec v2 document model (M1).

Design authority: docs/superpowers/specs/2026-11-28-pipeline-editor-console-design.md §3.1.

This module owns only the v2 *data model*: parsing/normalizing a ``schema_version: 2``
document with ordered ``NodeEntry`` fields and validated ``node_id`` keys. Runtime
assembly of ``nodes`` is deferred to M2 (``assemble_graph``); validation semantics live
in ``diagnostics.py``; v1->v2 upgrade in ``lift_v1.py``.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SCHEMA_VERSION: Literal[2] = 2

# §3.1: node_id is the canvas node id, observation-stream node_id, and event-archive
# node_id. Backbone ids come from the block a ``stages`` entry points at; attached-node
# ids must match this regex.
NODE_ID_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}")

# §3.1: in v2 these capabilities may only appear as nodes; remaining in ``options`` is
# an error (OPTIONS_KEY_MOVED) so the same capability cannot be expressed two ways.
MIGRATED_OPTIONS = frozenset(
    {
        "enable_visemes",
        "stv_model_name",
        "stv_device",
        "diarization",
        "diarization_model_name",
        "diarization_revision",
        "diarization_device",
        "diarization_dtype",
        "diarization_streaming_mode",
        "diarization_threshold",
    }
)


class AttachSpec(BaseModel):
    """Where a node attaches on the backbone: ``(node_role, point)``."""

    model_config = ConfigDict(extra="forbid")

    node: str
    point: str


class NodeEntry(BaseModel):
    """One attached node under the top-level ``nodes:`` map.

    Field order is fixed (§3.1): ``type / enabled / attach / settings / on_failure`` so
    two publishes with no substantive change are byte-identical. Pydantic v2 emits
    fields in definition order, which is what we rely on.
    """

    model_config = ConfigDict(extra="forbid")

    type: str
    enabled: bool = True
    attach: AttachSpec | None = None
    settings: dict[str, Any] = Field(default_factory=dict)
    on_failure: str | None = None


class PipelineSpecV2(BaseModel):
    """A ``schema_version: 2`` pipeline document.

    Input key order is irrelevant (Pydantic maps by name); output follows definition
    order. v1 documents must not be validated with this model — the engine's
    ``validate_config`` routes only ``schema_version == 2`` here.
    """

    model_config = ConfigDict(extra="allow")

    schema_version: Literal[2]
    models: dict[str, Any] = Field(default_factory=dict)
    blocks: dict[str, dict[str, Any]] = Field(default_factory=dict)
    nodes: dict[str, NodeEntry] = Field(default_factory=dict)
    runtime: dict[str, Any] = Field(default_factory=dict)
    pipelines: dict[str, dict[str, Any]] = Field(default_factory=dict)

    @field_validator("nodes")
    @classmethod
    def _validate_node_ids(cls, value: dict[str, NodeEntry]) -> dict[str, NodeEntry]:
        for key in value:
            if NODE_ID_RE.fullmatch(key) is None:
                raise ValueError(
                    f"invalid node_id {key!r}: must match {NODE_ID_RE.pattern}"
                )
        return value
