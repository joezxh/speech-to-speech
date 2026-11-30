from app.services import cfg_front_setting_catalog as cat
from app.services import hot_update_service
from app.services.cfg_template_service import HOT_FIELDS


def test_catalog_has_the_seven_front_fields_in_order():
    assert [f["key"] for f in cat.FIELD_CATALOG] == [
        "thresh", "min_silence_ms", "qwen3_asr_language",
        "init_chat_prompt", "instructions", "qwen3_tts_speaker", "voice",
    ]


def test_every_patch_agrees_with_the_template_alias_table():
    for field in cat.FIELD_CATALOG:
        assert field["patch"] == HOT_FIELDS[field["key"]]


def test_whitelist_marks_the_four_pushable_paths():
    assert hot_update_service.hot_whitelisted("audio.input.turn_detection.threshold")
    assert hot_update_service.hot_whitelisted("audio.input.turn_detection.silence_duration_ms")
    assert hot_update_service.hot_whitelisted("audio.input.transcription.language")
    assert hot_update_service.hot_whitelisted("instructions")
    assert not hot_update_service.hot_whitelisted("audio.output.voice")
    assert not hot_update_service.hot_whitelisted("model")


def test_patch_owner_resolves_the_two_shared_paths():
    assert cat.FIELD_BY_KEY["init_chat_prompt"]["patchOwner"] == "init_chat_prompt"
    assert cat.FIELD_BY_KEY["instructions"]["patchOwner"] == "init_chat_prompt"
    assert cat.FIELD_BY_KEY["qwen3_tts_speaker"]["patchOwner"] == "qwen3_tts_speaker"
    assert cat.FIELD_BY_KEY["voice"]["patchOwner"] == "qwen3_tts_speaker"


def test_label_and_hint_keys_are_root_level():
    for field in cat.FIELD_CATALOG:
        for key in (field["labelKey"], field["hintKey"]):
            assert key.startswith(("tpl.", "set.", "settings.f.")), key
