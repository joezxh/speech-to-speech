"""Voice encoder registry — the canonical production-side for ref_spk / ref_rvq.

Every TTS backend that supports voice cloning defines two things here:

* whether it **needs** precompute (``needs_precompute``)
* how to turn a reference WAV into ``spk.npy`` + ``rvq.npy`` (``encode``)

Consumers are in the same package (the per-backend TTS handlers read the
.npy files at inference time).  The registry keeps production + consumption
side by side — console only ever talks to :func:`precompute_voice`.

Adding a new backend is a two-line change in this module: register the
encoder class, then provide a matching ``*_tts_handler.py`` that consumes
whatever files you produce.  Console does not need to know anything new.
"""

from __future__ import annotations

import wave
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from speech_to_speech.unified_settings import get_settings


@dataclass
class PrecomputeResult:
    """Output of :func:`precompute_voice`.

    ``spk`` and ``rvq`` are numpy arrays already on CPU.  ``speech_to_speech``
    owns their exact shape/dtype contract with the consuming handler —
    console just ``np.save`` them.
    """

    spk: np.ndarray      # speaker embedding — shape varies by backend
    rvq: np.ndarray      # RVQ codebook — shape varies by backend


class VoiceEncoder(ABC):
    """Base class every TTS backend encoder must implement."""

    backend: str = ""

    def needs_precompute(self) -> bool:
        """Whether this backend wants precompute *at all*.

        The default is ``True`` — override to return ``False`` if your
        backend encodes ref_audio on the fly (faster-qwen3-tts torch backend
        is the canonical example).  The registry is also fine with simply
        **not registering** a backend at all — :func:`precompute_voice` then
        returns ``None`` and the caller skips precompute.
        """
        return True

    @abstractmethod
    def encode(self, ref_wav: Path, ref_text: str) -> PrecomputeResult:
        """Produce spk + rvq arrays from a reference WAV.

        Parameters
        ----------
        ref_wav:
            Path to a 16 kHz mono PCM WAV.  Validation (exists, ≥ min seconds)
            is done by the caller — you don't need to re-check.
        ref_text:
            Verbatim transcript of the reference audio.  May be empty for
            backends that don't need it (e.g. x-vector-only path).

        Returns
        -------
        PrecomputeResult
            ``.spk`` — speaker embedding (typically 1-D float32)
            ``.rvq`` — RVQ codebook (typically int64, shape varies by tokenizer)

        Raises
        ------
        RuntimeError | ImportError | OSError
            Any encoder failure — :func:`precompute_voice` catches all
            exceptions and converts them to a consistent error code.
        """


class Qwen3VoiceEncoder(VoiceEncoder):
    """qwen3 TTS — speaker embedding + RVQ codebook via qwen_tts package.

    Calls ``Qwen3TTSModel.create_voice_clone_prompt`` on CPU (device_map=cpu,
    float32).  The ref_code (RVQ) computation does not depend on ref_text —
    but the function rejects empty ref_text when ``x_vector_only_mode=False``,
    so we pass the caller's ref_text through (or a dummy).

    spk shape: ``(192,)`` float32
    rvq shape: ``(T,)`` int64 (25 Hz tokenizer) or ``(T, Q)`` int64 (12 Hz)

    When is precompute needed?
    * ggml runtime (qwentts-cpp) = **yes** — it only reads precomputed .npy
    * torch runtime (faster-qwen3-tts) = **no** — encodes ref_audio on the fly,
      and handler L312-316 actively rejects ref_spk/ref_rvq when ref_audio is
      present (they are mutually exclusive paths).

    We detect which runtime is installed by trying to import ``qwentts_cpp``.
    """

    backend = "qwen3"

    def needs_precompute(self) -> bool:
        """Precompute only when ggml runtime (qwentts-cpp) is available."""
        try:
            import qwentts_cpp  # noqa: PLC0415  # noqa: F401 - presence check only
        except ImportError:
            # torch runtime — ref_audio现场编码，不需要precompute
            return False
        return True

    def encode(self, ref_wav: Path, ref_text: str) -> PrecomputeResult:
        import torch  # noqa: PLC0415 - lazy, 1.7B model takes seconds to import
        from qwen_tts import Qwen3TTSModel  # noqa: PLC0415

        # Model path — mirror runtime's convention (env var first, repo id fallback)
        import os  # noqa: PLC0415

        model_path = (
            get_settings().get_str("blocks.tts.settings.qwen3_tts_model_name")
            or get_settings().get_str("integrations.paths.qwen3_tts_model_path")
            or get_settings().get_str("integrations.paths.qwen3_tts_repo")
            or "Qwen/Qwen3-TTS-Base"
        )
        model = Qwen3TTSModel.from_pretrained(
            model_path,
            device_map="cpu",
            torch_dtype=torch.float32,
            attn_implementation="eager",
        )

        # x_vector_only_mode=False → ICL path, needs non-empty ref_text.
        # ref_code computation itself does NOT depend on ref_text.
        safe_text = ref_text.strip() or "reference voice"
        prompt_items = model.create_voice_clone_prompt(
            ref_audio=str(ref_wav),
            ref_text=safe_text,
            x_vector_only_mode=False,
        )
        item = prompt_items[0]

        spk = item.ref_spk_embedding.detach().cpu().numpy().astype(np.float32)
        rvq = (
            item.ref_code.detach().cpu().numpy().astype(np.int64)
            if item.ref_code is not None
            else np.array([], dtype=np.int64)
        )
        return PrecomputeResult(spk=spk, rvq=rvq)


# --------------------------------------------------------------------------- #
# Placeholder — used when the real encoder cannot load (model path missing,
# OOM, network offline).  Produces files with the expected shape so the
# precompute pipeline flows end-to-end; downstream consumers get garbage
# and the caller (console) should keep status=failed.
# --------------------------------------------------------------------------- #


def _make_placeholder(ref_wav: Path, seconds: float) -> PrecomputeResult:
    """Lightweight fallback — no model, just write shape-correct arrays.

    spk: 192-d float32 (MFCC mean + std + delta-mean).
    rvq: int64 codes, ``seconds × 25`` length (25 fps reference).
    """
    try:
        import librosa  # noqa: PLC0415

        wav, sr = librosa.load(str(ref_wav), sr=16000, mono=True)
        mfcc = librosa.feature.mfcc(y=wav, sr=sr, n_mfcc=64)
        mean = mfcc.mean(axis=1)
        std = mfcc.std(axis=1)
        delta = librosa.feature.delta(mfcc)
        dmean = delta.mean(axis=1)
        spk = np.concatenate([mean, std, dmean]).astype(np.float32)
        assert spk.shape == (192,), f"placeholder spk shape={spk.shape}, expected (192,)"
    except Exception:  # noqa: BLE001 - librosa missing / wav broken
        spk = np.random.randn(192).astype(np.float32)

    codes_len = max(1, int(seconds * 25))
    rvq = np.random.randint(0, 1024, (codes_len,), dtype=np.int64)
    return PrecomputeResult(spk=spk, rvq=rvq)


# --------------------------------------------------------------------------- #
# Registry — add new backends here.  Key = voice.backend (same string the
# voice row carries), value = encoder instance.
# --------------------------------------------------------------------------- #


ENCODER_REGISTRY: dict[str, VoiceEncoder] = {
    "qwen3": Qwen3VoiceEncoder(),
}


def encoder_for(backend: str) -> VoiceEncoder | None:
    """Look up the encoder registered for ``backend``.

    Returns ``None`` when the backend has no registered encoder — this means
    precompute is not needed (e.g. torch backend encodes on the fly) or the
    backend is simply not supported yet.  Callers should treat ``None`` the
    same as :func:`needs_precompute` returning ``False``.
    """
    return ENCODER_REGISTRY.get(backend)


def needs_precompute(source: str, backend: str) -> bool:
    """Does this voice need spk/rvq precompute before it can be used?

    Delegates to the registered encoder's ``needs_precompute``.  An unknown
    backend returns ``False`` (don't crash — just skip precompute).
    ``source`` is checked here too because clone is the only source that
    ever needs encoder output (other sources produce no spk/rvq).
    """
    if source != "clone":
        return False
    encoder = encoder_for(backend)
    if encoder is None:
        return False
    return encoder.needs_precompute()


def precompute_voice(
    backend: str,
    ref_wav: Path,
    ref_text: str = "",
    *,
    fallback_placeholder: bool = False,
) -> PrecomputeResult | None:
    """Canonical entry point — console calls this, never the encoders directly.

    Parameters
    ----------
    backend:
        Voice row's backend field.  Selects which encoder to run.
    ref_wav:
        Path to reference WAV (already validated).
    ref_text:
        Verbatim transcript of the reference audio.
    fallback_placeholder:
        If ``True`` and the real encoder fails, return a shape-correct
        placeholder instead of raising.  Caller decides whether placeholder
        counts as success or failure (console treats it as failure —
        produces files but keeps status=failed so the retry button still
        appears and the user knows something went wrong).

    Returns
    -------
    PrecomputeResult | None
        ``None`` when the backend has no encoder registered (skip precompute).

    Raises
    ------
    RuntimeError
        Real encoder failed *and* ``fallback_placeholder=False``.
    """
    encoder = encoder_for(backend)
    if encoder is None:
        return None

    # WAV length — used by placeholder fallback (so don't skip it even in
    # the real path; cheap and avoids re-reading in the fallback branch).
    try:
        with wave.open(str(ref_wav)) as h:
            seconds = h.getnframes() / max(1, h.getframerate())
    except (OSError, wave.Error) as exc:
        raise RuntimeError(f"reference audio is unreadable: {exc}") from exc

    try:
        return encoder.encode(ref_wav, ref_text)
    except Exception as exc:  # noqa: BLE001 - any encoder failure
        if fallback_placeholder:
            return _make_placeholder(ref_wav, seconds)
        raise RuntimeError(f"encoder {backend!r} failed: {exc}") from exc
