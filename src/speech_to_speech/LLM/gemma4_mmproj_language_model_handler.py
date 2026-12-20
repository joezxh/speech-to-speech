"""Gemma4 + mmproj audio-enabled DuplexKit handler (W4, spec B).

This backend is the same bridge adapter as :class:`DuplexKVLanguageModelHandler`
with one extension: when the pipeline delivers raw user PCM on
``GenerateResponseRequest.audio``, the samples are chunked into little-endian
float32 probes and pushed through ``push_probe(pcm_f32_b64=...)`` for the
server-side multimodal projector path.

Robustness: if the bridge rejects the audio probe with an audio/mmproj
capability status (400/415/501 with an audio marker in the body) and
``text_only_fallback`` is enabled, the handler degrades *once* per handler
instance to the normal text probe + SSE speak path so a session never fails
solely because the deployed bridge lacks mmproj support.

This is an independent selectable LLM backend; it does **not** touch the STT
stage, voice prints or emotion handling (``stt_enabled`` defaults to false).
"""

from __future__ import annotations

import base64
import logging
from typing import Any

import numpy as np

from speech_to_speech.LLM.duplex_kv_bridge_client import KVBridgeStatusError
from speech_to_speech.LLM.duplex_kv_language_model_handler import (
    DuplexKVLanguageModelHandler,
)
from speech_to_speech.arguments_classes.gemma4_mmproj_language_model_arguments import (
    Gemma4MmprojLanguageModelArguments,
)

logger = logging.getLogger(__name__)

#: HTTP statuses that conventionally signal "this media capability is absent".
_AUDIO_CAPABILITY_STATUSES = frozenset({400, 415, 501})

#: Lower-cased body markers tying an error specifically to the audio/mmproj path.
_AUDIO_CAPABILITY_MARKERS = (
    "audio",
    "mmproj",
    "pcm",
    "multimodal",
    "multi-modal",
    "unsupported media",
    "unsupported content type",
    "wav",
)


def chunk_pcm_f32(
    audio: Any,
    input_sample_rate: int = Gemma4MmprojLanguageModelArguments.input_sample_rate,
    chunk_ms: int = Gemma4MmprojLanguageModelArguments.chunk_ms,
) -> list[str]:
    """Split mono float PCM into base64 little-endian float32 chunks.

    Parameters
    ----------
    audio:
        1-D array-like of float samples (``np.ndarray``, list, ...).
        Multi-channel arrays are flattened in row order; the s2s pipeline
        normally delivers mono PCM.
    input_sample_rate:
        Sample rate of *audio* in Hz.
    chunk_ms:
        Target duration of each chunk in milliseconds.

    Returns
    -------
    list[str]
        Base64-encoded ``<f4`` byte blocks. The final chunk may be shorter.
        Decoding each value and interpreting it as little-endian float32
        reconstructs the source samples.
    """

    arr = np.asarray(audio, dtype=np.float32)
    if arr.size == 0:
        return []
    arr = arr.reshape(-1)
    samples_per_chunk = max(1, (int(input_sample_rate) * int(chunk_ms)) // 1000)

    chunks: list[str] = []
    for start in range(0, arr.shape[0], samples_per_chunk):
        block = np.ascontiguousarray(arr[start : start + samples_per_chunk]).astype("<f4", copy=False)
        chunks.append(base64.b64encode(block.tobytes()).decode("ascii"))
    return chunks


def is_audio_capability_error(exc: BaseException) -> bool:
    """Whether *exc* looks like the bridge refusing the mmproj/audio path."""

    if not isinstance(exc, KVBridgeStatusError):
        return False
    if exc.status_code not in _AUDIO_CAPABILITY_STATUSES:
        return False
    body = (getattr(exc, "body", "") or "").lower()
    return any(marker in body for marker in _AUDIO_CAPABILITY_MARKERS)


class Gemma4MmprojLanguageModelHandler(DuplexKVLanguageModelHandler):
    """DuplexKit bridge handler with optional PCM/mmproj probing and fallback."""

    def setup(  # type: ignore[override]
        self,
        *,
        audio_enabled: bool = Gemma4MmprojLanguageModelArguments.audio_enabled,
        input_sample_rate: int = Gemma4MmprojLanguageModelArguments.input_sample_rate,
        chunk_ms: int = Gemma4MmprojLanguageModelArguments.chunk_ms,
        audio_open_prefix: str = Gemma4MmprojLanguageModelArguments.audio_open_prefix,
        text_only_fallback: bool = Gemma4MmprojLanguageModelArguments.text_only_fallback,
        stt_enabled: bool = Gemma4MmprojLanguageModelArguments.stt_enabled,
        **kwargs: Any,
    ) -> None:
        super().setup(**kwargs)
        self.audio_enabled = audio_enabled
        self.input_sample_rate = int(input_sample_rate)
        self.chunk_ms = int(chunk_ms)
        self.audio_open_prefix = audio_open_prefix
        self.text_only_fallback = text_only_fallback
        self.stt_enabled = stt_enabled

    def _push_user_input(
        self,
        bridge: Any,
        request: Any,
        messages: list[dict[str, Any]],
        user_text: str,
        session_id: str,
    ) -> None:
        audio = getattr(request, "audio", None)

        if self.audio_enabled and audio is not None and not self._audio_fallback_used:
            # Use the rate attached to the actual samples; do not resample.
            # The deployment must align pipeline PCM rate with the mmproj
            # profile (default 24 kHz); chunking by the real rate preserves
            # the requested chunk duration either way.
            actual_rate = int(getattr(request, "audio_sample_rate", 0) or self.input_sample_rate)
            if actual_rate != self.input_sample_rate:
                logger.debug(
                    "Gemma4 mmproj probe at %d Hz differs from configured %d Hz; "
                    "no resampling is performed by this handler.",
                    actual_rate,
                    self.input_sample_rate,
                )
            try:
                chunks = chunk_pcm_f32(audio, actual_rate, self.chunk_ms)
                if chunks:
                    for chunk_b64 in chunks:
                        bridge.push_probe(pcm_f32_b64=chunk_b64, session_id=session_id)
                    # Audio carries the user turn in the mmproj path; a
                    # duplicate text probe could double-feed the server feeder.
                    return
            except KVBridgeStatusError as exc:
                if self.text_only_fallback and is_audio_capability_error(exc):
                    logger.warning(
                        "DuplexKit bridge rejected the mmproj audio probe (%s); "
                        "falling back to text-only for this handler instance.",
                        exc,
                    )
                    self._audio_fallback_used = True
                else:
                    raise

        # No audio, audio disabled, or a one-shot text fallback: use the
        # standard text probe path from spec A.
        super()._push_user_input(bridge, request, messages, user_text, session_id)


__all__ = [
    "Gemma4MmprojLanguageModelHandler",
    "chunk_pcm_f32",
    "is_audio_capability_error",
]
