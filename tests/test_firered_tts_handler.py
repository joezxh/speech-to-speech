"""FireRedTTS3 handler tests.

The handler is exercised with a fake model: only the thin adapter calls
(``firered_tts_handler.synthesize_tts3`` / ``load_tts3``) are monkeypatched,
so no fireredtts3 import is needed here.
"""

from inspect import signature
from pathlib import Path
from threading import Event

import numpy as np
import pytest

from speech_to_speech.api.openai_realtime.runtime_config import RuntimeConfig
from speech_to_speech.model_registry import ModelWeightsMissingError
from speech_to_speech.pipeline.handler_types import TTSInput
from speech_to_speech.pipeline.messages import AUDIO_RESPONSE_DONE, EndOfResponse
from speech_to_speech.TTS import firered_tts_handler
from speech_to_speech.TTS.firered_tts_handler import FireRedTTSHandler


def _handler(ref_audio: str = "ref.wav", **overrides) -> FireRedTTSHandler:
    handler = object.__new__(FireRedTTSHandler)
    handler.model = object()
    handler.sample_rate = 24000
    handler.ref_audio = ref_audio
    handler.ref_text = "参考文本"
    handler.gen_params = {
        "language": "zh",
        "text_normalize": True,
        "n_timesteps": 10,
        "inference_cfg": 2.0,
        "seed": 1234,
    }
    for key, value in overrides.items():
        setattr(handler, key, value)
    return handler


def _sine(seconds: float, rate: int) -> np.ndarray:
    return (0.2 * np.sin(2 * np.pi * 1000 * np.arange(int(seconds * rate)) / rate)).astype(np.float32)


def _input(text: str = "你好", **overrides) -> TTSInput:
    return TTSInput(text=text, language_code="zh", tts_language_code="zh", **overrides)


def _session_voice(name: str) -> RuntimeConfig:
    config = RuntimeConfig()
    config.session.audio.output.voice = name
    return config


def _blocks(handler: FireRedTTSHandler, tts_input) -> list:
    return list(handler.process(tts_input))


@pytest.mark.parametrize("rate", [24000, 22050])
def test_output_is_16k_int16_padded_blocks(monkeypatch, rate):
    monkeypatch.setattr(firered_tts_handler, "synthesize_tts3", lambda *a, **k: (_sine(1.0, rate), rate))
    handler = _handler()
    handler.sample_rate = rate

    blocks = _blocks(handler, _input("一句"))

    assert all(block.dtype == np.int16 and block.size == 512 for block in blocks)
    assert abs(sum(block.size for block in blocks) - 16000) <= 2 * 512


def test_end_of_response_emits_done():
    assert _blocks(_handler(), EndOfResponse(turn_id="t", turn_revision=1)) == [AUDIO_RESPONSE_DONE]


def test_session_voice_override_that_is_an_audio_path_is_used(monkeypatch):
    refs: list[str] = []
    monkeypatch.setattr(
        firered_tts_handler,
        "synthesize_tts3",
        lambda model, text, *, ref_audio, **kw: refs.append(ref_audio) or (_sine(0.1, 24000), 24000),
    )
    monkeypatch.setattr(
        firered_tts_handler, "_resolve_audio_path", lambda value: value if value == "b.wav" else None
    )

    list(_handler().process(_input("一句", runtime_config=_session_voice("b.wav"))))

    assert refs == ["b.wav"]


def test_session_voice_override_that_is_a_preset_name_is_ignored(monkeypatch):
    refs: list[str] = []
    monkeypatch.setattr(
        firered_tts_handler,
        "synthesize_tts3",
        lambda model, text, *, ref_audio, **kw: refs.append(ref_audio) or (_sine(0.1, 24000), 24000),
    )
    monkeypatch.setattr(firered_tts_handler, "_resolve_audio_path", lambda value: None)

    list(_handler().process(_input("一句", runtime_config=_session_voice("aiden"))))

    assert refs == ["ref.wav"]


def test_setup_without_optional_package_names_the_git_install(monkeypatch, tmp_path):
    def missing(*args, **kwargs):
        raise ModuleNotFoundError("No module named 'fireredtts3'")

    monkeypatch.setattr(firered_tts_handler, "load_tts3", missing)
    ref = Path(tmp_path) / "ref.wav"
    ref.write_bytes(b"")
    handler = FireRedTTSHandler.__new__(FireRedTTSHandler)
    with pytest.raises(ImportError, match=r"FireRedTTS3"):
        handler.setup(Event(), model_name="org/model", device="cpu", ref_audio=str(ref))


def test_setup_requires_an_existing_reference_audio(monkeypatch):
    monkeypatch.setattr(firered_tts_handler, "load_tts3", lambda *a, **k: object())
    handler = FireRedTTSHandler.__new__(FireRedTTSHandler)
    with pytest.raises(ModelWeightsMissingError, match="ref_audio"):
        handler.setup(Event(), model_name="m", device="cpu", ref_audio="/missing/ref.wav")


def test_synthesize_chunks_for_rest_yields_native_audio(monkeypatch):
    monkeypatch.setattr(firered_tts_handler, "synthesize_tts3", lambda *a, **k: (_sine(0.1, 24000), 24000))
    assert next(_handler()._synthesize_chunks("你好")).dtype == np.float32


def test_setup_wires_config_gen_params_and_language_capabilities(monkeypatch, tmp_path):
    calls: dict[str, object] = {}

    def fake_load_tts3(model_name, *, device, use_half):
        calls["model_name"] = model_name
        calls["device"] = device
        calls["use_half"] = use_half
        return object()

    ref = Path(tmp_path) / "ref.wav"
    ref.write_bytes(b"")
    monkeypatch.setattr(firered_tts_handler, "load_tts3", fake_load_tts3)

    handler = FireRedTTSHandler.__new__(FireRedTTSHandler)
    handler.setup(
        Event(),
        model_name="D:/cache/FireRedTTS3",
        device="cpu",
        use_half=True,
        ref_audio=str(ref),
        ref_text=None,
        language="zh",
        language_detect=False,
        text_normalize=True,
        n_timesteps=10,
        inference_cfg=2.0,
        seed=1234,
    )

    assert calls == {"model_name": "D:/cache/FireRedTTS3", "device": "cpu", "use_half": True}
    assert handler.ref_audio == str(ref)
    assert handler.sample_rate == 24000
    assert handler.gen_params == {
        "language": "zh",
        "text_normalize": True,
        "n_timesteps": 10,
        "inference_cfg": 2.0,
        "seed": 1234,
    }
    assert handler.language_capabilities.supports_auto is False


def test_gen_params_match_the_real_adapter_signature():
    """A stale gen_params key (e.g. language_detect) would kill every synthesis."""
    from speech_to_speech.TTS.firered_tts_adapter import synthesize_tts3

    handler = _handler()
    accepted = set(signature(synthesize_tts3).parameters)
    assert set(handler.gen_params) <= accepted
    assert "language_detect" not in accepted
