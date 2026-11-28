"""lift_v1_to_v2 tests (M1 Task E, R10)."""

from __future__ import annotations

import copy

from speech_to_speech.pipeline.spec.diagnostics import collect_diagnostics
from speech_to_speech.pipeline.spec.lift_v1 import LiftChange, lift_v1_to_v2, suggest_node_id

V1_DOC = {
    "schema_version": 1,
    "blocks": {
        "vad": {"kind": "vad", "backend": "silero"},
        "stt": {"kind": "stt", "backend": "openai"},
        "llm": {"kind": "llm", "backend": "chat-completions"},
        "tts": {"kind": "tts", "backend": "openai"},
    },
    "pipelines": {
        "p": {
            "stages": {"vad": "vad", "stt": "stt", "llm": "llm", "tts": "tts"},
            "options": {
                "enable_visemes": True,
                "stv_model_name": "stv",
                "diarization": True,
                "diarization_model_name": "d",
            },
        }
    },
}


def test_lift_creates_visemes_node_from_options():
    lifted, changes = lift_v1_to_v2(V1_DOC)
    assert "visemes" in lifted["nodes"]
    assert lifted["nodes"]["visemes"]["type"] == "lipsync"
    assert lifted["nodes"]["visemes"]["settings"]["model"] == "stv"
    # migrated keys are removed from options
    opts = lifted["pipelines"]["p"]["options"]
    assert "enable_visemes" not in opts
    assert "stv_model_name" not in opts


def test_lift_creates_diarization_node():
    lifted, changes = lift_v1_to_v2(V1_DOC)
    assert "diarization" in lifted["nodes"]
    node = lifted["nodes"]["diarization"]
    assert node["type"] == "speaker_diarization"
    assert node["settings"]["model"] == "d"
    assert node["attach"] == {"node": "vad", "point": "post"}
    opts = lifted["pipelines"]["p"]["options"]
    assert "diarization" not in opts
    assert "diarization_model_name" not in opts


def test_lift_records_add_node_changes():
    _, changes = lift_v1_to_v2(V1_DOC)
    kinds = {c.kind for c in changes}
    assert "add_node" in kinds
    assert any(c.detail == "visemes" for c in changes if c.kind == "add_node")
    assert any(c.detail == "diarization" for c in changes if c.kind == "add_node")


def test_lift_does_not_mutate_input():
    original = copy.deepcopy(V1_DOC)
    lift_v1_to_v2(V1_DOC)
    assert V1_DOC == original


def test_already_v2_passthrough():
    v2 = copy.deepcopy(V1_DOC)
    v2["nodes"] = {"visemes": {"type": "lipsync"}}
    lifted, changes = lift_v1_to_v2(v2)
    assert changes == []
    assert lifted["nodes"] == {"visemes": {"type": "lipsync"}}


def test_lift_rename_block_key_preview():
    # R10: a block key that violates the node_id regex gets a rename preview and the
    # pipelines.*.stages reference is rewritten to the suggested id.
    doc = copy.deepcopy(V1_DOC)
    doc["blocks"]["1bad"] = doc["blocks"].pop("vad")
    doc["pipelines"]["p"]["stages"]["vad"] = "1bad"
    lifted, changes = lift_v1_to_v2(doc)
    assert "1bad" not in lifted["blocks"]
    assert "n_1bad" in lifted["blocks"]
    assert lifted["pipelines"]["p"]["stages"]["vad"] == "n_1bad"
    rename = next(c for c in changes if c.kind == "rename_block")
    assert rename.detail == "1bad -> n_1bad"


def test_suggest_node_id_rules():
    assert suggest_node_id("1bad") == "n_1bad"
    assert suggest_node_id("bad key") == "bad_key"
    assert suggest_node_id("good_id") == "good_id"
    assert len(suggest_node_id("a" * 100)) == 64
    assert suggest_node_id("") == "node"


def test_lift_semantic_equivalence():
    # The lifted v2 document must validate cleanly (0 error diagnostics) so an upgrade
    # preview is always publishable.
    lifted, _ = lift_v1_to_v2(V1_DOC)
    errors = [d for d in collect_diagnostics(lifted) if d.level == "error"]
    assert errors == []


def test_lift_change_shape():
    _, changes = lift_v1_to_v2(V1_DOC)
    assert all(isinstance(c, LiftChange) for c in changes)
    assert all(isinstance(c.path, tuple) for c in changes)
