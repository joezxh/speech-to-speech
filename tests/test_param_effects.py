"""param_effects 运行时真源测试（生成物完整性 + 两级值域校验）。"""

from __future__ import annotations

import yaml
from pathlib import Path

import pytest

from speech_to_speech.agent.param_effects import (
    BACKEND_FIELD_SPECS,
    COVERAGE,
    FIELD_SPECS,
    PARAM_EFFECTS,
    PARAM_STATS,
    effect_of,
    split_catalog_key,
    validate_backend_patch,
    validate_stage_patch,
)

ROOT = Path(__file__).parent.parent
CATALOG = ROOT / "docs" / "scene" / "parameter-catalog.yaml"


def test_stats_match_catalog():
    doc = yaml.safe_load(CATALOG.read_text(encoding="utf-8"))
    params = doc["parameters"]
    assert len(params) == len(PARAM_EFFECTS) == 149
    stats = {"hot": 0, "restart": 0, "container": 0}
    for p in params:
        assert effect_of(p["yaml_path"]) == p["effect"], p["yaml_path"]
        stats[p["effect"]] += 1
    assert PARAM_STATS == stats
    hot, restart, container = stats["hot"], stats["restart"], stats["container"]
    assert f"{hot + restart}/{len(params)}" == COVERAGE
    # 覆盖率目标：≥130/149
    assert hot + restart >= 130
    # 未覆盖项 = process_env 容器类
    assert container == sum(1 for p in params if p["yaml_path"].startswith("runtime.process_env."))


def test_split_catalog_key_is_engine_field_name():
    assert split_catalog_key("blocks.stt.settings.stt_language") == ("stt", "stt_language")
    assert split_catalog_key("blocks.vad.settings.thresh") == ("vad", "thresh")
    assert split_catalog_key("blocks.llm.settings.model_name") == ("llm", "model_name")
    assert split_catalog_key("runtime.server.port") == (None, None)


def test_stage_patch_type_rejection():
    ok, rejected = validate_stage_patch("vad", {"thresh": "loud", "min_silence_ms": 700})
    assert ok == {"min_silence_ms": 700}
    assert rejected == [("thresh", "expected number, got str")]


def test_stage_patch_unknown_field_passes_through():
    ok, rejected = validate_stage_patch("llm", {"custom_unknown": object()})
    assert "custom_unknown" in ok
    assert rejected == []


def test_backend_patch_range_rejection():
    # qwen3 的 tts_device choices 含 cuda/mlx/cpu；kitten 只有 cpu。
    specs = BACKEND_FIELD_SPECS["tts"]
    assert "qwen3" in specs and "cuda" in specs["qwen3"]["tts_device"]["choices"]
    ok, rejected = validate_backend_patch("tts", "kitten", {"tts_device": "cuda"})
    assert ok == {}
    assert rejected and rejected[0][0] == "tts_device" and "not in choices" in rejected[0][1]

    ok, _ = validate_backend_patch("tts", "qwen3", {"tts_device": "cuda"})
    assert ok == {"tts_device": "cuda"}


def test_stage_specs_cover_hot_catalog_keys():
    """每个 hot catalog 键在 FIELD_SPECS 有字段且 metadata hot=True（生成期已校验）。"""
    for key, effect in PARAM_EFFECTS.items():
        if effect != "hot":
            continue
        stage, field = split_catalog_key(key)
        spec = FIELD_SPECS[stage][field]
        assert spec["hot"] is True, key
