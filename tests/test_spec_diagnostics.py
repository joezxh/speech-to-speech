"""collect_diagnostics tests (M1 Task D)."""

from __future__ import annotations

import copy

from speech_to_speech.pipeline.node_registry import NODE_REGISTRY, NodeSpec
from speech_to_speech.pipeline.spec.diagnostics import Diagnostic, collect_diagnostics

CLEAN_V2 = {
    "schema_version": 2,
    "models": {},
    "blocks": {
        "vad": {"kind": "vad", "backend": "silero"},
        "stt": {"kind": "stt", "backend": "qwen3-asr"},
        "llm": {"kind": "llm", "backend": "chat-completions"},
        "tts": {"kind": "tts", "backend": "voxcpm"},
    },
    "nodes": {
        "diarization": {
            "type": "speaker_diarization",
            "attach": {"node": "vad", "point": "post"},
            "on_failure": "skip",
        },
        "visemes": {
            "type": "lipsync",
            "attach": {"node": "tts", "point": "inline_post"},
            "on_failure": "pass_through",
        },
        "frame_extractor": {
            "type": "frame_extractor",
            "enabled": False,
            "attach": {"node": "vad", "point": "post"},
        },
    },
    "runtime": {},
    "pipelines": {"prod": {"stages": {}, "options": {"enable_live_transcription": False}}},
}


def _codes(diags):
    return {d.code for d in diags}


def test_clean_v2_doc_has_no_errors():
    diags = collect_diagnostics(CLEAN_V2)
    assert [d for d in diags if d.level == "error"] == []


def test_unknown_node_type():
    doc = copy.deepcopy(CLEAN_V2)
    doc["nodes"]["weird"] = {"type": "nope"}
    assert "NODE_UNKNOWN_TYPE" in _codes(collect_diagnostics(doc))


def test_placeholder_enabled():
    doc = copy.deepcopy(CLEAN_V2)
    doc["nodes"]["frame_extractor"]["enabled"] = True
    assert "NODE_PLACEHOLDER_ENABLED" in _codes(collect_diagnostics(doc))


def test_bad_failure_policy():
    # lipsync only allows pass_through; fail_turn is out of its allowed set.
    doc = copy.deepcopy(CLEAN_V2)
    doc["nodes"]["visemes"]["on_failure"] = "fail_turn"
    assert "NODE_BAD_FAILURE_POLICY" in _codes(collect_diagnostics(doc))


def test_fail_turn_requires_text_output_queue_context(monkeypatch):
    # A node type that DOES allow fail_turn but lacks text_output_queue in its contexts
    # must trigger NODE_CONTEXT_UNAVAILABLE (and NOT NODE_BAD_FAILURE_POLICY).
    fake = NodeSpec(
        type="fake_failturn",
        impl="worker",
        anchors=(("vad", "post"),),
        ports_in=(),
        ports_out=(),
        contexts=frozenset({"cancel"}),  # no text_output_queue
        startup_failure=frozenset(),
        runtime_failure=frozenset({"fail_turn"}),
        settings_type=None,
        data_in="",
        singleton=True,
        since="1.1.0",
    )
    monkeypatch.setitem(NODE_REGISTRY, "fake_failturn", fake)
    doc = copy.deepcopy(CLEAN_V2)
    doc["nodes"]["n1"] = {"type": "fake_failturn", "on_failure": "fail_turn"}
    diags = collect_diagnostics(doc)
    codes = _codes(diags)
    assert "NODE_CONTEXT_UNAVAILABLE" in codes
    assert "NODE_BAD_FAILURE_POLICY" not in codes


def test_dup_singleton_type():
    doc = copy.deepcopy(CLEAN_V2)
    doc["nodes"]["diarization2"] = {
        "type": "speaker_diarization",
        "attach": {"node": "vad", "point": "post"},
    }
    assert "NODE_DUP_TYPE_SINGLETON" in _codes(collect_diagnostics(doc))


def test_bad_anchor():
    # diarization only attaches at (vad, post).
    doc = copy.deepcopy(CLEAN_V2)
    doc["nodes"]["diarization"]["attach"] = {"node": "stt", "point": "post"}
    assert "NODE_BAD_ANCHOR" in _codes(collect_diagnostics(doc))


def test_options_moved_key():
    doc = copy.deepcopy(CLEAN_V2)
    doc["pipelines"]["prod"]["options"]["enable_visemes"] = True
    assert "OPTIONS_KEY_MOVED" in _codes(collect_diagnostics(doc))


def test_composition_stt_bypass_without_audio_llm():
    class _Caps:
        supports_audio_input = False

    class _Backend:
        capabilities = _Caps()

    regs = {"llm": {"chat-completions": _Backend()}}
    doc = copy.deepcopy(CLEAN_V2)
    doc["blocks"]["stt"]["backend"] = "none"
    doc["pipelines"]["prod"]["stages"] = {"llm": "llm", "stt": "stt"}
    codes = _codes(collect_diagnostics(doc, registries=regs))
    assert "COMPOSITION_STT_BYPASS" in codes


def test_composition_skipped_without_registries():
    # No registries → composition rules skipped, no crash, no false positives.
    doc = copy.deepcopy(CLEAN_V2)
    doc["blocks"]["stt"]["backend"] = "none"
    doc["pipelines"]["prod"]["stages"] = {"llm": "llm", "stt": "stt"}
    codes = _codes(collect_diagnostics(doc))
    assert "COMPOSITION_STT_BYPASS" not in codes


def test_diagnostic_shape():
    doc = copy.deepcopy(CLEAN_V2)
    doc["nodes"]["weird"] = {"type": "nope"}
    diags = collect_diagnostics(doc)
    d = next(d for d in diags if d.code == "NODE_UNKNOWN_TYPE")
    assert isinstance(d, Diagnostic)
    assert d.level == "error"
    assert d.path == ("nodes", "weird")
    assert d.params["type"] == "nope"
