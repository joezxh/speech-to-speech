"""NodeSpec registry tests (M1 Task C)."""

from __future__ import annotations

from speech_to_speech.pipeline.node_registry import (
    NODE_REGISTRY,
    Impl,
    NodeSpec,
    get_node_spec,
)


def test_registry_has_four_initial_types():
    assert set(NODE_REGISTRY) == {
        "speaker_diarization",
        "lipsync",
        "frame_extractor",
        "vision_captioner",
    }


def test_lipsync_contexts_require_text_output_queue():
    # R2: fail_turn-capable nodes route failure events via text_output_queue, so a
    # node whose contexts lack it can never legitimately declare fail_turn. lipsync
    # declares text_output_queue because it is an inline handler on the audio path.
    assert "text_output_queue" in NODE_REGISTRY["lipsync"].contexts
    assert "cancel" in NODE_REGISTRY["lipsync"].contexts


def test_speaker_diarization_default_policies():
    spec = NODE_REGISTRY["speaker_diarization"]
    assert spec.impl == "worker"
    assert spec.startup_failure == frozenset({"disable_node"})
    assert spec.runtime_failure == frozenset({"skip"})
    assert spec.singleton is True


def test_lipsync_is_inline_handler_thread():
    spec = NODE_REGISTRY["lipsync"]
    assert spec.impl == "handler_thread"
    assert ("tts", "inline_post") in spec.anchors


def test_placeholder_impl_not_runnable():
    assert NODE_REGISTRY["frame_extractor"].impl == "placeholder"
    assert NODE_REGISTRY["vision_captioner"].impl == "placeholder"


def test_frame_extractor_data_in_is_client_track():
    # R5: frame_extractor triggers at vad.post but its data source is the client video
    # track, not the anchor tap.
    assert NODE_REGISTRY["frame_extractor"].data_in == "client_track"
    assert NODE_REGISTRY["vision_captioner"].data_in == "frame_extractor"


def test_get_node_spec_unknown_returns_none():
    assert get_node_spec("does_not_exist") is None
    assert get_node_spec("lipsync") is NODE_REGISTRY["lipsync"]


def test_impl_literal_values():
    assert set(Impl.__args__) == {  # type: ignore[attr-defined]
        "handler_thread",
        "worker",
        "sidecar_sink",
        "placeholder",
    }


def test_every_spec_has_required_fields():
    for spec in NODE_REGISTRY.values():
        assert isinstance(spec, NodeSpec)
        assert isinstance(spec.contexts, frozenset)
        assert isinstance(spec.anchors, tuple)
        assert spec.since
