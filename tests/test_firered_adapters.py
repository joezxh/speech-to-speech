"""Adapter-level tests with fake official models (no GPU / no firered imports)."""

import contextlib
import wave
from pathlib import Path

import numpy as np
import soundfile as sf
import torch

from speech_to_speech.STT import firered_asr2_adapter as stt_adapter
from speech_to_speech.TTS import firered_tts_adapter as tts_adapter


def test_aed_transcribe_writes_a_temp_16k_wav_and_cleans_it_up():
    seen: dict[str, object] = {}

    class FakeAED:
        def transcribe(self, batch_uttid, batch_wav_path):
            seen["ids"] = batch_uttid
            path = Path(batch_wav_path[0])
            seen["path"] = batch_wav_path[0]
            seen["exists"] = path.is_file()
            with wave.open(str(path), "rb") as wav:
                seen["rate"] = wav.getframerate()
                seen["channels"] = wav.getnchannels()
                seen["frames"] = wav.getnframes()
            return [{"text": "  你好世界  "}]

    result = stt_adapter.transcribe(FakeAED(), np.zeros(1600, dtype=np.float32), language="zh")

    assert result == "你好世界"
    assert seen["ids"] == ["s2s"]
    assert seen["exists"] is True
    assert seen["rate"] == 16000
    assert seen["channels"] == 1
    assert seen["frames"] == 1600
    assert not Path(seen["path"]).exists()


def test_tts_adapter_passes_tag_language_and_adapter_known_kwargs(tmp_path, monkeypatch):
    ref = tmp_path / "ref.wav"
    sf.write(ref, np.zeros(1600, dtype=np.float32), 16000)
    monkeypatch.setattr(torch, "autocast", lambda *a, **k: contextlib.nullcontext())

    class FakeTensor:
        def __init__(self, array):
            self.array = array

        def detach(self):
            return self

        def cpu(self):
            return self

        def float(self):
            return self

        def numpy(self):
            return self.array

    class FakeTTS:
        def generate(self, *, text, language, prompt_text, prompt_audio, prompt_audio_sr,
                     n_timesteps, inference_cfg, seed, do_tn):
            seen.update(text=text, language=language, prompt_text=prompt_text,
                        prompt_audio_sr=prompt_audio_sr, n_timesteps=n_timesteps,
                        inference_cfg=inference_cfg, seed=seed, do_tn=do_tn)
            return FakeTensor(np.ones(2400, dtype=np.float32)), 24000

    seen: dict[str, object] = {}
    samples, sr = tts_adapter.synthesize_tts3(
        FakeTTS(), "你好", ref_audio=str(ref), ref_text="参考", language="zh",
        text_normalize=True, n_timesteps=10, inference_cfg=2.0, seed=1234,
    )

    assert sr == 24000
    assert samples.shape == (2400,)
    assert seen["language"] == "Chinese"
    assert seen["prompt_text"] == "参考"
    assert seen["prompt_audio_sr"] == 16000
    assert seen["n_timesteps"] == 10
    assert seen["inference_cfg"] == 2.0
    assert seen["seed"] == 1234
    assert seen["do_tn"] is True
    assert "language_detect" not in seen


def test_auto_language_is_passed_as_none():
    assert tts_adapter._language_tag("auto") is None
    assert tts_adapter._language_tag(" zh ") == "Chinese"
    assert tts_adapter._language_tag("Chinese") == "Chinese"
