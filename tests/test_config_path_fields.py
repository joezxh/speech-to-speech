import os

from speech_to_speech.arguments_classes.firered_asr2_aed_stt_arguments import (
    FireRedASR2AEDSTTHandlerArguments,
)
from speech_to_speech.arguments_classes.firered_tts3_arguments import FireRedTTS3HandlerArguments
from speech_to_speech.config import ConfigDocument, _settings


def test_firered_paths_resolve_relative_to_the_yaml_directory(tmp_path):
    document = ConfigDocument(path=tmp_path / "prod.yaml", data={})

    tts = _settings(
        document,
        {"firered_tts3_ref_audio": "ref.wav"},
        FireRedTTS3HandlerArguments,
        ("blocks", "tts-main"),
        os.environ,
    )
    stt = _settings(
        document,
        {"firered_asr2_aed_model_name": "models/aed"},
        FireRedASR2AEDSTTHandlerArguments,
        ("blocks", "stt-main"),
        os.environ,
    )

    assert tts["firered_tts3_ref_audio"] == str(tmp_path / "ref.wav")
    assert stt["firered_asr2_aed_model_name"] == str(tmp_path / "models" / "aed")


def test_firered_tts3_model_name_resolves_relative_to_the_yaml_directory(tmp_path):
    document = ConfigDocument(path=tmp_path / "prod.yaml", data={})

    tts = _settings(
        document,
        {"firered_tts3_model_name": "models/tts3"},
        FireRedTTS3HandlerArguments,
        ("blocks", "tts-main"),
        os.environ,
    )

    assert tts["firered_tts3_model_name"] == str(tmp_path / "models" / "tts3")
