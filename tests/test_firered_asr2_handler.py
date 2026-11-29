"""FireRedASR2-AED STT handler tests.

The handler is exercised with a fake model: only the thin adapter calls
(``firered_asr2_handler.transcribe`` / ``load_aed``) are monkeypatched, so no
FireRedASR2S import is needed here.
"""

from pathlib import Path

import numpy as np
import pytest

from speech_to_speech.pipeline.messages import (
    PartialTranscription,
    Transcription,
    TranscriptionFailure,
    VADAudio,
)
from speech_to_speech.STT import firered_asr2_handler
from speech_to_speech.STT.firered_asr2_handler import FireRedASR2Handler


class _FakeMonitor:
    def trace(self, *args, **kwargs):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def set_output(self, **kwargs):
        pass


def _handler(language: str = "zh", max_utterance_s: float = 30.0) -> FireRedASR2Handler:
    handler = object.__new__(FireRedASR2Handler)
    handler.model = object()
    handler.model_name = "fake"
    handler.language = language
    handler.max_utterance_s = max_utterance_s
    handler.monitor = _FakeMonitor()
    return handler


def _vad(seconds: float, mode: str) -> VADAudio:
    return VADAudio(
        audio=np.zeros(int(seconds * 16000), dtype=np.float32),
        mode=mode,
        turn_id="t",
        turn_revision=1,
    )


@pytest.mark.parametrize("mode", ["progressive", "final"])
def test_emits_pipeline_transcription_events(monkeypatch, mode):
    seen: list[np.ndarray] = []
    monkeypatch.setattr(
        firered_asr2_handler,
        "transcribe",
        lambda model, audio, *, language: seen.append(audio) or "北京今天晴",
    )
    out = list(_handler().process(_vad(2.0, mode)))

    assert isinstance(out[0], PartialTranscription if mode == "progressive" else Transcription)
    assert out[0].text == "北京今天晴"
    assert seen[0].dtype == np.float32 and seen[0].size == 32000


def test_final_carries_configured_language(monkeypatch):
    monkeypatch.setattr(firered_asr2_handler, "transcribe", lambda *a, **k: "你好")
    out = list(_handler(language="zh").process(_vad(1.0, "final")))

    assert out[0].language_code == "zh"


def test_final_auto_language_yields_none(monkeypatch):
    monkeypatch.setattr(firered_asr2_handler, "transcribe", lambda *a, **k: "你好")
    out = list(_handler(language="auto").process(_vad(1.0, "final")))

    assert out[0].language_code is None


def test_overlong_audio_is_truncated(monkeypatch):
    sizes: list[int] = []
    monkeypatch.setattr(
        firered_asr2_handler,
        "transcribe",
        lambda model, audio, *, language: sizes.append(audio.size) or "x",
    )

    list(_handler(max_utterance_s=30.0).process(_vad(90.0, "final")))

    assert sizes == [30 * 16000]


def test_empty_final_text_emits_nothing(monkeypatch):
    monkeypatch.setattr(firered_asr2_handler, "transcribe", lambda *a, **k: "")
    assert list(_handler().process(_vad(1.0, "final"))) == []


def test_progressive_failure_is_swallowed_and_final_failure_is_reported(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("cuda oom")

    monkeypatch.setattr(firered_asr2_handler, "transcribe", boom)
    assert list(_handler().process(_vad(1.0, "progressive"))) == []
    out = list(_handler().process(_vad(1.0, "final")))
    assert isinstance(out[0], TranscriptionFailure)
    assert "RuntimeError" in out[0].message


def test_transcribe_for_rest_returns_text_and_language_tuple(monkeypatch):
    monkeypatch.setattr(firered_asr2_handler, "transcribe", lambda *a, **k: "文本")
    assert _handler()._transcribe(np.zeros(1600, dtype=np.float32), "zh") == ("文本", "zh")
    assert _handler(language="auto")._transcribe(np.zeros(1600, dtype=np.float32), None) == ("文本", None)


def test_setup_without_optional_package_names_the_git_install(monkeypatch):
    def missing(*args, **kwargs):
        raise ModuleNotFoundError("No module named 'fireredasr2s'")

    monkeypatch.setattr(firered_asr2_handler, "load_aed", missing)
    handler = FireRedASR2Handler.__new__(FireRedASR2Handler)
    with pytest.raises(ImportError, match=r"FireRedASR2S"):
        handler.setup(model_name="org/model", device="cpu")


def test_setup_with_missing_local_model_dir_raises_weights_missing(monkeypatch):
    handler = FireRedASR2Handler.__new__(FireRedASR2Handler)

    def fail(*args, **kwargs):
        raise AssertionError("load_aed must not be called for a missing local path")

    monkeypatch.setattr(firered_asr2_handler, "load_aed", fail)
    from speech_to_speech.model_registry import ModelWeightsMissingError

    with pytest.raises(ModelWeightsMissingError, match="missing"):
        handler.setup(
            model_name=r"D:/missing/FireRedASR2-AED",
            device="cpu",
            use_half=True,
            language="zh",
            max_utterance_s=30.0,
        )


def test_setup_wires_config_and_warms_up(monkeypatch, tmp_path):
    calls: dict[str, object] = {}

    def fake_load_aed(model_name, *, device, use_half):
        calls["model_name"] = model_name
        calls["device"] = device
        calls["use_half"] = use_half
        return object()

    monkeypatch.setattr(firered_asr2_handler, "load_aed", fake_load_aed)
    monkeypatch.setattr(
        firered_asr2_handler,
        "transcribe",
        lambda *a, **k: "",
    )
    handler = FireRedASR2Handler.__new__(FireRedASR2Handler)
    handler.monitor = _FakeMonitor()
    model_dir = str(tmp_path / "FireRedASR2-AED")
    Path(model_dir).mkdir()
    handler.setup(
        model_name=model_dir,
        device="cpu",
        use_half=True,
        language="zh",
        max_utterance_s=30.0,
        gen_kwargs={},
    )

    assert calls == {"model_name": model_dir, "device": "cpu", "use_half": True}
    assert handler.language == "zh"
    assert handler.max_utterance_s == 30.0
    assert handler.language_capabilities.supports_language_selection is True
    assert handler.language_capabilities.supports_auto is False
