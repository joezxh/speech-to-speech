"""NodeSpec registry (M1 Task C).

Design authority: docs/superpowers/specs/2026-11-28-pipeline-editor-console-design.md §4.2.

A ``NodeSpec`` declares a node type's static contract: how it runs (``impl``), where it
attaches on the backbone (``anchors``), the runtime contexts it needs (``contexts``),
and the failure policies it is allowed to declare (``startup_failure`` /
``runtime_failure``). ``diagnostics.py`` validates a v2 document's ``nodes:`` against
this registry; M2's ``assemble_graph`` consumes the same declarations to build the
runtime graph.

M1 ships the four initial node types from §4.2. Actual data-plane port wiring and
``settings_type`` models are filled in by M2 (catalog + graph assembly); the fields are
present here so validation can reference them without re-importing the registry.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from speech_to_speech import __version__ as _ENGINE_VERSION

Impl = Literal["handler_thread", "worker", "sidecar_sink", "placeholder"]

# (node_role, point) — where the node attaches on the backbone.
Anchor = tuple[str, str]


@dataclass(frozen=True)
class NodeSpec:
    """Static contract for one node type (§4.2)."""

    type: str
    impl: Impl
    anchors: tuple[Anchor, ...]
    ports_in: tuple[str, ...]
    ports_out: tuple[str, ...]
    contexts: frozenset[str]
    startup_failure: frozenset[str]
    runtime_failure: frozenset[str]
    settings_type: type | None
    data_in: str
    singleton: bool
    since: str


def _spec(
    type_name: str,
    impl: Impl,
    anchors: tuple[Anchor, ...],
    *,
    contexts: frozenset[str] = frozenset(),
    startup_failure: frozenset[str] = frozenset(),
    runtime_failure: frozenset[str] = frozenset(),
    settings_type: type | None = None,
    data_in: str = "",
    singleton: bool = True,
) -> NodeSpec:
    return NodeSpec(
        type=type_name,
        impl=impl,
        anchors=anchors,
        ports_in=(),
        ports_out=(),
        contexts=contexts,
        startup_failure=startup_failure,
        runtime_failure=runtime_failure,
        settings_type=settings_type,
        data_in=data_in,
        singleton=singleton,
        since=_ENGINE_VERSION,
    )


NODE_REGISTRY: dict[str, NodeSpec] = {
    # R5: diarization triggers at vad.post; audio tap is the default data source.
    "speaker_diarization": _spec(
        "speaker_diarization",
        "worker",
        (("vad", "post"),),
        contexts=frozenset({"cancel"}),
        startup_failure=frozenset({"disable_node"}),
        runtime_failure=frozenset({"skip"}),
    ),
    # R2: lipsync is an inline handler on the tts audio path; it needs text_output_queue
    # so a fail_turn policy (if ever allowed) could emit ResponseFailedEvent on the
    # bypass queue rather than queue_out. Default policies remain pass_through.
    "lipsync": _spec(
        "lipsync",
        "handler_thread",
        (("tts", "inline_post"),),
        contexts=frozenset({"cancel", "text_output_queue"}),
        startup_failure=frozenset({"pass_through"}),
        runtime_failure=frozenset({"pass_through"}),
    ),
    # R5: frame_extractor attaches at vad.post for timing but its data source is the
    # client video track, not the vad tap (data_in = "client_track").
    "frame_extractor": _spec(
        "frame_extractor",
        "placeholder",
        (("vad", "post"),),
        data_in="client_track",
    ),
    "vision_captioner": _spec(
        "vision_captioner",
        "placeholder",
        (("llm", "pre"),),
        data_in="frame_extractor",
    ),
}


def get_node_spec(type_name: str) -> NodeSpec | None:
    """Return the NodeSpec for ``type_name`` or None if the type is unknown."""
    return NODE_REGISTRY.get(type_name)
