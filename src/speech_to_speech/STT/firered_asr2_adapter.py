"""Thin adapter around the FireRedASR2S suite's AED transcriber.

The FireRedASR2 suite ships no PyPI package; it is installed from git and only
this module touches its API, so the rest of the STT handler stays testable with
fake models. Official call shapes (FireRedASR2S ``fireredasr2s/fireredasr2/asr.py``):

    from fireredasr2s.fireredasr2 import FireRedAsr2, FireRedAsr2Config
    model = FireRedAsr2.from_pretrained("aed", model_dir, FireRedAsr2Config(...))
    results = model.transcribe(["uttid"], [wav_path])  # 16 kHz wav *file path*
"""

from __future__ import annotations

import wave
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

import numpy as np

SAMPLE_RATE = 16000
_UTT_ID = "s2s"


def load_aed(model_name: str, *, device: str, use_half: bool) -> Any:
    """Load the AED model from a local checkpoint directory.

    ``language`` is deliberately absent: FireRedASR2-AED has no language
    parameter (Task 0 spike finding) — the configured language is applied by
    the handler as output metadata only.
    """
    from fireredasr2s.fireredasr2 import FireRedAsr2, FireRedAsr2Config

    # beam_size=1: the official realtime CLI default (the dataclass default is 3).
    # On the acceptance sample both beams returned identical text, beam 1 ran
    # ~20% faster (2.1s vs 2.7s for 6s audio).
    config = FireRedAsr2Config(use_gpu=device != "cpu", use_half=use_half, beam_size=1)
    return FireRedAsr2.from_pretrained("aed", model_name, config)


def transcribe(model: Any, audio: np.ndarray, *, language: str | None = None) -> str:
    """Transcribe one 16 kHz float32 segment.

    The official model reads a wav file path rather than an array, so the
    segment is written to a temporary 16-bit PCM wav per call. ``language`` is
    accepted for signature stability with the handler but is never forwarded:
    AED is language-agnostic and emits text without punctuation.
    """
    pcm = np.clip(np.asarray(audio, dtype=np.float32) * 32767.0, -32768, 32767)
    pcm = pcm.astype(np.int16)
    with NamedTemporaryFile(suffix=".wav", delete=False) as handle:
        wav_path = Path(handle.name)
    try:
        with wave.open(str(wav_path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(SAMPLE_RATE)
            wav.writeframes(pcm.tobytes())
        results = model.transcribe([_UTT_ID], [str(wav_path)])
    finally:
        wav_path.unlink(missing_ok=True)
    text = results[0].get("text", "") if results else ""
    return (text or "").strip()
