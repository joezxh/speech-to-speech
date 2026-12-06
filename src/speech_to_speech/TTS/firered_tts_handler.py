"""FireRedTTS3 (FireRedTeam) zero-shot voice-cloning TTS backend.

Output is resampled from the model's native 24 kHz to the pipeline contract:
16 kHz, mono, int16, 512-sample blocks. The voice comes from a reference clip
(``firered_tts3_ref_audio``); a session may override it with another audio file
path (preset speaker names are ignored — this backend has no built-in voices).
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from pathlib import Path
from threading import Event
from typing import Any

import numpy as np
import soxr

from speech_to_speech.model_registry import ModelWeightsMissingError
from speech_to_speech.pipeline.cancel_scope import CancelScope
from speech_to_speech.pipeline.console import console
from speech_to_speech.pipeline.handler_types import TTSIn, TTSOut
from speech_to_speech.pipeline.messages import AUDIO_RESPONSE_DONE, EndOfResponse
from speech_to_speech.pipeline.speculative_turns import SpeculativeTurnTracker
from speech_to_speech.speech_languages import SpeechLanguageCapabilities
from speech_to_speech.TTS.base_tts_handler import BaseTTSHandler
from speech_to_speech.TTS.firered_tts_adapter import load_tts3, synthesize_tts3
from speech_to_speech.TTS.pcm_blocks import PCMBlockBuffer
from speech_to_speech.utils.utils import TORCH_DEVICES, resolve_device

logger = logging.getLogger(__name__)

PIPELINE_SAMPLE_RATE = 16000
BLOCKSIZE = 512
DEFAULT_MODEL_NAME = "FireRedTeam/FireRedTTS3"
# REDAE codec output (fireredtts3/redae/redae.py: audio_sample_rate=24000).
DEFAULT_NATIVE_SAMPLE_RATE = 24000


class FireRedTTSHandler(BaseTTSHandler):
    def setup(
        self,
        should_listen: Event,
        model_name: str = DEFAULT_MODEL_NAME,
        device: str = "auto",
        use_half: bool = True,
        ref_audio: str | None = None,
        ref_text: str | None = None,
        language: str = "zh",
        language_detect: bool = False,
        text_normalize: bool = True,
        n_timesteps: int = 10,
        inference_cfg: float = 2.0,
        seed: int = 1234,
        cancel_scope: CancelScope | None = None,
        speculative_turns: SpeculativeTurnTracker | None = None,
        pronunciation_dict: Optional[dict[str, str] | str] = None,
        tts_instruction: Optional[str] = None,
        **_kwargs: object,
    ) -> None:
        self.should_listen = should_listen
        self.model_name = model_name
        self.device = device
        self.resolved_device = resolve_device(device, TORCH_DEVICES, "FireRed-TTS3")
        self.use_half = use_half
        self.cancel_scope = cancel_scope
        self.speculative_turns = speculative_turns
        # P4: PronunciationSupportMixin 字段（无原生支持）
        self.pronunciation_dict = pronunciation_dict
        self.tts_instruction = tts_instruction
        if pronunciation_dict or tts_instruction:
            logger.debug("Pronunciation dict / instruction set but no native support in FireRedTTS3Handler")

        resolved_ref = _resolve_audio_path(ref_audio or "")
        if resolved_ref is None:
            raise ModelWeightsMissingError(
                "FireRedTTS3 requires firered_tts3_ref_audio to point to an existing "
                f"reference audio file for zero-shot cloning. Got: {ref_audio!r}"
            )
        self.ref_audio = str(resolved_ref)
        if not ref_text:
            logger.warning(
                "FireRed-TTS3: firered_tts3_ref_text is empty; cloning quality degrades "
                "without a verbatim transcript of the reference audio."
            )
        self.ref_text = ref_text

        try:
            self.model = load_tts3(model_name, device=self.resolved_device, use_half=use_half)
        except ModuleNotFoundError as exc:
            raise ImportError(
                "FireRedTTS3 synthesis requires the fireredtts3 package from the official "
                "checkout, which has no PyPI release. Install it from git with "
                '`pip install "git+https://github.com/FireRedTeam/FireRedTTS3.git" --no-deps` '
                "or put the checkout on PYTHONPATH."
            ) from exc
        self.sample_rate = DEFAULT_NATIVE_SAMPLE_RATE

        self.gen_params: dict[str, Any] = {
            "language": None if language_detect else language,
            "text_normalize": bool(text_normalize),
            "n_timesteps": int(n_timesteps),
            "inference_cfg": float(inference_cfg),
            "seed": int(seed),
        }
        self.language_capabilities = SpeechLanguageCapabilities(
            supports_language_selection=True,
            supports_auto=bool(language_detect),
        )

        logger.info(
            "Loaded FireRedTTS3 model=%s device=%s sample_rate=%d ref_audio=%s",
            model_name,
            self.resolved_device,
            self.sample_rate,
            self.ref_audio,
        )

    def _synthesize_chunks(self, text: str) -> Iterator[np.ndarray]:
        samples, _rate = synthesize_tts3(
            self.model,
            text,
            ref_audio=self.ref_audio,
            ref_text=self.ref_text,
            **self.gen_params,
        )
        yield np.asarray(samples, dtype=np.float32).reshape(-1)

    def process(self, tts_input: TTSIn) -> Iterator[TTSOut]:
        if isinstance(tts_input, EndOfResponse):
            if self._gate_end_of_response(tts_input):
                yield AUDIO_RESPONSE_DONE
            return

        if not self._admit_input(tts_input):
            return

        self._apply_session_voice_override(tts_input)

        text = tts_input.text
        if not text.strip():
            return

        cancel_gen = self.cancel_scope.generation if self.cancel_scope else None
        console.print(f"[green]ASSISTANT: {text}")
        timer = self._latency_timer(tts_input, cancel_gen)

        resampler = (
            soxr.ResampleStream(self.sample_rate, PIPELINE_SAMPLE_RATE, 1, dtype="float32", quality="HQ")
            if self.sample_rate != PIPELINE_SAMPLE_RATE
            else None
        )
        blocks = PCMBlockBuffer(BLOCKSIZE)
        heard_audio = False

        def emit(samples: np.ndarray) -> Iterator[TTSOut]:
            for block in blocks.push(_to_pcm16(samples)):
                if self._is_stale(cancel_gen):
                    return
                timer.first_yield()
                yield block

        try:
            for chunk in self._synthesize_chunks(text):
                if self._is_stale(cancel_gen):
                    logger.info("FireRed-TTS3 output cancelled (interruption)")
                    return
                samples = np.asarray(chunk, dtype=np.float32).reshape(-1)
                if samples.size == 0:
                    continue
                if not heard_audio:
                    heard_audio = True
                    timer.first_provider_audio()
                converted = resampler.resample_chunk(samples) if resampler is not None else samples
                yield from emit(converted)
        except Exception as exc:  # noqa: BLE001
            logger.error("FireRed-TTS3 synthesis failed: %s: %s", type(exc).__name__, exc)
            return

        if self._is_stale(cancel_gen):
            logger.info("FireRed-TTS3 output cancelled (interruption)")
            return
        if not heard_audio:
            logger.error("FireRed-TTS3 returned no audio")
            return

        if resampler is not None:
            yield from emit(resampler.resample_chunk(np.empty(0, dtype=np.float32), last=True))

        tail = next(blocks.flush(), None)
        if tail is not None:
            if tail.size < BLOCKSIZE:
                tail = np.pad(tail, (0, BLOCKSIZE - tail.size))
            timer.first_yield()
            yield tail

    def _apply_session_voice_override(self, tts_input: Any) -> None:
        """Switch the reference clip if the session carries an audio-file voice.

        Response-level ``audio.output.voice`` wins over the session value. Values
        that are not resolvable audio paths (preset speaker names) are ignored —
        this backend has no built-in voices.
        """
        session_voice: str | None = None
        response = getattr(tts_input, "response", None)
        if response is not None and getattr(response, "audio", None) and response.audio.output:
            voice = response.audio.output.voice
            session_voice = str(voice) if voice else None
        if not session_voice:
            runtime_config = getattr(tts_input, "runtime_config", None)
            if runtime_config is not None:
                audio = runtime_config.session.audio
                output = audio.output if audio is not None else None
                voice = output.voice if output is not None else None
                session_voice = str(voice) if voice else None
        if not session_voice:
            return

        if _resolve_audio_path(session_voice) is not None:
            self.ref_audio = session_voice
            return

        logger.warning(
            "Ignoring FireRed-TTS3 session voice override because it is not an audio file path: %r",
            session_voice,
        )


def _resolve_audio_path(audio: Any) -> Path | None:
    """Resolve a voice value to an existing audio file path, else ``None``."""
    if not isinstance(audio, (str, Path)) or not audio:
        return None

    candidate = Path(audio).expanduser()
    repo_root = Path(__file__).resolve().parents[1]
    search_paths = [candidate] if candidate.is_absolute() else [Path.cwd() / candidate, repo_root / candidate]

    seen: set[str] = set()
    for path in search_paths:
        normalized = str(path)
        if normalized in seen:
            continue
        seen.add(normalized)
        if path.exists() and path.is_file():
            return path
    return None


def _to_pcm16(samples: np.ndarray) -> np.ndarray:
    """Map mono float samples to the int16 range the pipeline expects."""
    pcm = np.clip(samples * 32767.0, -32768, 32767)
    return np.ascontiguousarray(pcm.astype(np.int16))
