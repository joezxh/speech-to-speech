"""PipelineSpecV2 document model tests (M1 Task A)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from speech_to_speech.pipeline.spec.document import (
    MIGRATED_OPTIONS,
    NODE_ID_RE,
    PipelineSpecV2,
)

EXAMPLE_V2 = {
    "schema_version": 2,
    "models": {},
    "blocks": {
        "vad": {"kind": "vad", "backend": "silero", "settings": {"min_silence_ms": 450}},
        "stt": {"kind": "stt", "backend": "qwen3-asr", "settings": {"qwen3_asr_model_name": "x"}},
        "llm": {"kind": "llm", "backend": "chat-completions", "settings": {"model_name": "m"}},
        "tts": {"kind": "tts", "backend": "voxcpm", "settings": {"voxcpm_tts_streaming": True}},
    },
    "nodes": {
        "diarization": {
            "type": "speaker_diarization",
            "enabled": True,
            "attach": {"node": "vad", "point": "post"},
            "settings": {"model": "d", "dtype": "bfloat16"},
            "on_failure": "skip",
        },
        "visemes": {
            "type": "lipsync",
            "enabled": True,
            "attach": {"node": "tts", "point": "inline_post"},
            "settings": {"model": "s", "device": "cpu"},
            "on_failure": "pass_through",
        },
        "frame_extractor": {
            "type": "frame_extractor",
            "enabled": False,
            "attach": {"node": "vad", "point": "post"},
            "settings": {"strategy": "on_speech_start", "max_fps": 1},
        },
    },
    "runtime": {"server": {"host": "0.0.0.0", "port": 8765}},
    "pipelines": {
        "prod": {
            "stages": {"vad": "vad", "stt": "stt", "llm": "llm", "tts": "tts"},
            "num_pipelines": 1,
            "options": {"enable_live_transcription": False},
        }
    },
}


def test_v2_model_parses_example_doc():
    spec = PipelineSpecV2.model_validate(EXAMPLE_V2)
    assert spec.schema_version == 2
    assert spec.nodes["diarization"].type == "speaker_diarization"
    assert spec.nodes["visemes"].on_failure == "pass_through"
    assert spec.nodes["frame_extractor"].enabled is False


def test_input_key_order_does_not_matter():
    # Keys reordered on input must still validate (input is order-insensitive).
    reordered = dict(reversed(list(EXAMPLE_V2.items())))
    spec = PipelineSpecV2.model_validate(reordered)
    assert spec.schema_version == 2


@pytest.mark.parametrize("bad", ["1bad", "", "a" * 65, "bad key", "bad.key"])
def test_node_id_regex_rejects_bad_names(bad):
    doc = {
        "schema_version": 2,
        "models": {},
        "blocks": {},
        "nodes": {bad: {"type": "lipsync"}},
        "runtime": {},
        "pipelines": {},
    }
    with pytest.raises(ValidationError):
        PipelineSpecV2.model_validate(doc)


@pytest.mark.parametrize("good", ["diarization_1", "visemes", "A", "a-b_c"])
def test_node_id_regex_accepts_good_names(good):
    assert NODE_ID_RE.fullmatch(good) is not None


def test_migrated_options_constant_complete():
    # §3.1: the ten keys that may no longer appear in v2 options.
    expected = {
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
    assert MIGRATED_OPTIONS == expected


def test_dump_preserves_node_field_order():
    spec = PipelineSpecV2.model_validate(EXAMPLE_V2)
    node = spec.nodes["diarization"].model_dump()
    assert list(node.keys()) == ["type", "enabled", "attach", "settings", "on_failure"]
