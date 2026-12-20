from types import SimpleNamespace

import pytest

from app.core.errors import ApiError
from app.services import model_capability as mc


def _card(**caps):
    base = {
        "metadata_schema_version": 1,
        "voice_capabilities": {
            "supported": True, "modes": ["builtin", "cloned"], "defaultMode": "builtin",
            "defaultVoiceId": "v1", "voiceIds": ["v1"], "allowUserVoice": True,
        },
        "emotion_capabilities": {
            "supported": True, "modes": ["preset", "intensity"], "defaultMode": "preset",
            "emotions": ["neutral", "happy"], "defaultEmotion": "neutral",
            "intensity": {"min": 0, "max": 1, "step": 0.1, "default": 0.5},
            "paramKey": "tts.emotion", "intensityParamKey": "tts.emotion_intensity",
        },
        "language_capabilities": {
            "supported": True, "defaultLanguage": "zh-CN", "languages": ["zh-CN", "en-US"],
            "autoDetect": True,
        },
        "dialect_capabilities": {
            "supported": True, "defaultDialect": "zh-CN:mandarin",
            "dialects": [
                {"code": "zh-CN:mandarin", "label": "普通话", "language": "zh-CN"},
                {"code": "zh-CN:cantonese", "label": "粤语", "language": "zh-CN"},
            ],
        },
        "speed_capabilities": {
            "supported": True, "default": 1.0, "min": 0.5, "max": 2.0,
            "step": 0.05, "unit": "x", "paramKey": "tts.speed",
        },
    }
    base.update(caps)
    kind = base.pop("kind", "tts")
    kinds = base.pop("kinds", [kind])
    return SimpleNamespace(kind=kind, kinds=kinds, **base)


def test_valid_capability_metadata():
    mc.validate_capability_metadata(mc.capabilities_of(_card()), card_kind="tts")
    # 字典口径：候选集中在 options_by_category 中，自定义值应被拒绝。
    options = {
        "voice": {"v1"}, "emotion": {"neutral", "happy"},
        "language": {"zh-CN", "en-US"},
        "dialect": {"zh-CN:mandarin", "zh-CN:cantonese"}, "speed": {"1"},
    }
    mc.validate_capability_metadata(mc.capabilities_of(_card()), card_kind="tts", options_by_category=options)
    with pytest.raises(ApiError) as exc:
        mc.validate_capability_metadata(
            mc.capabilities_of(_card(emotion_capabilities={
                "supported": True, "modes": ["preset"], "emotions": ["neutral", "custom"],
                "defaultEmotion": "neutral",
            })), card_kind="tts", options_by_category=options,
        )
    assert exc.value.detail[0]["field"] == "emotionCapabilities.emotions"


def test_invalid_language_and_dialect():
    card = _card(language_capabilities={
        "supported": True, "defaultLanguage": "fr-FR", "languages": ["zh-CN"],
    })
    with pytest.raises(ApiError) as exc:
        mc.validate_capability_metadata(mc.capabilities_of(card), card_kind="tts")
    assert exc.value.code == "MODEL_CAPABILITY_VALUE_OUT_OF_RANGE"


def test_mutex_and_range():
    card = _card()
    with pytest.raises(ApiError) as exc:
        mc.validate_params(card, "tts", {"voiceMode": "builtin", "refAudio": "/tmp/a.wav"})
    assert exc.value.code == "MODEL_CAPABILITY_COMBINATION_CONFLICT"

    with pytest.raises(ApiError) as exc:
        mc.validate_params(card, "tts", {"speed": 3.0})
    assert exc.value.code == "MODEL_CAPABILITY_VALUE_OUT_OF_RANGE"

    with pytest.raises(ApiError) as exc:
        mc.validate_params(card, "tts", {"language": "en-US", "dialect": "zh-CN:cantonese"})
    assert exc.value.code == "DIALECT_LANGUAGE_MISMATCH"


def test_stt_three_capabilities_and_llm_rejects_capabilities():
    stt = SimpleNamespace(
        kind="stt", kinds=["stt"], metadata_schema_version=1,
        voice_capabilities={}, speed_capabilities={},
        emotion_capabilities={"supported": True, "modes": ["preset"], "emotions": ["neutral", "happy"], "defaultEmotion": "neutral"},
        language_capabilities={"supported": True, "languages": ["zh-CN"], "defaultLanguage": "zh-CN"},
        dialect_capabilities={"supported": True, "dialects": [{"code": "zh-CN:mandarin", "label": "普通话", "language": "zh-CN"}], "defaultDialect": "zh-CN:mandarin"},
    )
    mc.validate_capability_metadata(mc.capabilities_of(stt), card_kind="stt")
    mc.validate_params(stt, "stt", {"language": "zh-CN", "dialect": "zh-CN:mandarin", "emotion": "happy"})
    with pytest.raises(ApiError):
        mc.validate_params(stt, "stt", {"voiceId": "v1"})

    llm = _card(kind="llm", kinds=["llm"])
    with pytest.raises(ApiError) as exc:
        mc.validate_capability_metadata(mc.capabilities_of(llm), card_kind="llm")
    assert exc.value.code == "MODEL_CAPABILITY_VALUE_OUT_OF_RANGE"


def test_defaults_and_filters():
    card = _card()
    defaults = mc.resolve_defaults(card, "tts")
    assert defaults["tts.speed"] == 1.0
    assert defaults["tts.language"] == "zh-CN"
    assert mc.matches_filters(card, language="en-US", dialect="zh-CN:cantonese", emotion="happy",
                              voice_mode="cloned", supports_speed=True)
    assert not mc.matches_filters(card, language="fr-FR")
