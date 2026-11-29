import copy

from app.services import validator_service

_BASE = {
    "schema_version": 1,
    "runtime": {},
    "blocks": {
        "vad": {"kind": "vad", "backend": "silero"},
        "stt": {"kind": "stt", "backend": "openai"},
        "llm": {"kind": "llm", "backend": "chat-completions"},
        "tts": {"kind": "tts", "backend": "openai"},
    },
    "pipelines": {
        "prod": {"stages": {"vad": "vad", "stt": "stt", "llm": "llm", "tts": "tts"}}
    },
}


def _structure_errors(doc):
    return validator_service._check_structure(copy.deepcopy(doc), "prod")


def test_unparseable_yaml_is_reported_not_raised():
    result = validator_service.validate("blocks: [", "prod", entries={})
    assert result["ok"] is False
    assert result["mode"] == "structural"
    assert result["checks"]["parse"] == "failed"


def test_a_sequence_top_level_is_refused():
    result = validator_service.validate("- a\n- b\n", "prod", entries={})
    assert result["ok"] is False
    assert "not a mapping" in result["errors"][0]["message"]


def test_missing_speech_to_speech_degrades_to_structural(monkeypatch):
    # §11.2: structural mode must be reported, never silently treated as a pass.
    monkeypatch.setattr(validator_service, "_runtime", lambda: None)
    result = validator_service.validate("schema_version: 1\n", "prod", entries={})
    assert result["mode"] == "structural"
    assert result["checks"]["load"].startswith("skipped")


# --- M1 Task H: console structural validation accepts v2 (models / nodes / sv 1|2) ---


def test_v1_doc_still_validates_structurally():
    assert _structure_errors(_BASE) == []


def test_v2_doc_with_nodes_is_accepted():
    doc = copy.deepcopy(_BASE)
    doc["schema_version"] = 2
    doc["nodes"] = {"diarization": {"type": "speaker_diarization"}}
    assert _structure_errors(doc) == []


def test_v2_doc_with_models_is_accepted():
    doc = copy.deepcopy(_BASE)
    doc["schema_version"] = 2
    doc["models"] = {}
    assert _structure_errors(doc) == []


def test_v2_doc_with_both_models_and_nodes_is_accepted():
    doc = copy.deepcopy(_BASE)
    doc["schema_version"] = 2
    doc["models"] = {}
    doc["nodes"] = {"diarization": {"type": "speaker_diarization"}}
    assert _structure_errors(doc) == []


def test_schema_version_3_is_still_rejected():
    doc = copy.deepcopy(_BASE)
    doc["schema_version"] = 3
    errors = _structure_errors(doc)
    assert any(e["field"] == "schema_version" for e in errors)


def test_unknown_top_level_key_still_rejected():
    doc = copy.deepcopy(_BASE)
    doc["bogus"] = 1
    errors = _structure_errors(doc)
    assert any("unknown top-level keys" in e["message"] for e in errors)
