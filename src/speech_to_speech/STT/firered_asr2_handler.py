from __future__ import annotations

import logging
from pathlib import Path
from time import perf_counter
from typing import Any, Iterator, Optional

import numpy as np

from speech_to_speech.model_registry import ModelWeightsMissingError
from speech_to_speech.pipeline.handler_types import STTIn, STTOut
from speech_to_speech.pipeline.messages import (
    PartialTranscription,
    Transcription,
    TranscriptionFailure,
)
from speech_to_speech.speech_languages import SpeechLanguageCapabilities
from speech_to_speech.STT.base_stt_handler import BaseSTTHandler
from speech_to_speech.STT.firered_asr2_adapter import load_aed, transcribe
from speech_to_speech.utils.utils import TORCH_DEVICES, resolve_device

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "FireRedTeam/FireRedASR2-AED"
SAMPLE_RATE = 16000


def _looks_like_local_path(model_name: str) -> bool:
    expanded = Path(model_name).expanduser()
    return expanded.is_absolute() or model_name.startswith((".", "~")) or "\\" in model_name


class FireRedASR2Handler(BaseSTTHandler):
    """Transcribe VAD segments with FireRedASR2-AED.

    Language policy: AED has no language parameter (Task 0 spike finding), so the
    configured ``language`` is only attached to final transcriptions as
    ``language_code`` metadata; ``"auto"`` stays unlabelled. Output text carries no
    punctuation (the suite's Punc module is a later stage).
    """

    sample_rate = SAMPLE_RATE

    def setup(
        self,
        model_name: str = DEFAULT_MODEL,
        device: str = "auto",
        use_half: bool = True,
        language: str = "zh",
        max_utterance_s: float = 30.0,
        gen_kwargs: dict[str, Any] | None = None,
        # P2 HotwordSupportMixin 字段（可选，默认 None 表示不生效）
        hotwords: Optional[list[str] | str] = None,
        instruction: Optional[str] = None,
    ) -> None:
        logger.info("Loading FireRedASR2-AED STT model: %s", model_name)
        self.model_name = model_name
        self.device = resolve_device(device, TORCH_DEVICES, "FireRed-ASR2")
        self.language = language
        self.max_utterance_s = max_utterance_s
        # gen_kwargs is injected by the argument base class; AED decode options
        # are fixed by the official config, so it is accepted and ignored.

        # P2: 热词 / 指令（FireRed-ASR2 AED 无原生热词支持，暂存字段但 warn）
        self.hotwords = self._load_hotwords(hotwords)
        self.instruction = instruction.strip() if instruction else None
        if self.hotwords:
            logger.debug("%s: hotwords set but backend has no native hotword support", self.__class__.__name__)
        if self.instruction:
            logger.debug("%s: instruction set but backend has no native instruction support", self.__class__.__name__)

        if _looks_like_local_path(model_name) and not Path(model_name).expanduser().exists():
            raise ModelWeightsMissingError(
                f"FireRedASR2-AED weights not found at {model_name!r}. "
                "Download them (cmvn.ark / model.pth.tar / dict.txt / train_bpe1000.model) "
                "or point firered_asr2_aed_model_name at an existing checkpoint directory."
            )
        try:
            self.model = load_aed(model_name, device=self.device, use_half=use_half)
        except ModuleNotFoundError as exc:
            raise ImportError(
                "FireRedASR2 STT requires the FireRedASR2S suite, which has no PyPI "
                "package. Install it from git with "
                '`pip install "git+https://github.com/FireRedTeam/FireRedASR2S.git" --no-deps`.'
            ) from exc

        self.language_capabilities = SpeechLanguageCapabilities(
            supports_language_selection=True,
            supports_auto=(language == "auto"),
        )
        try:
            self.warmup()
        except Exception:
            logger.warning(
                "%s warmup failed; handler construction continues",
                self.__class__.__name__,
                exc_info=True,
            )

    def warmup(self) -> None:
        logger.info("Warming up %s", self.__class__.__name__)
        start = perf_counter()
        self._transcribe(np.zeros(SAMPLE_RATE, dtype=np.float32), self.language)
        logger.info("%s: warmed up! time: %.3f s", self.__class__.__name__, perf_counter() - start)

    def _transcribe(self, audio: np.ndarray, language: str | None) -> tuple[str | None, str | None]:
        """Run one transcription. Return (text, language code).

        AED cannot detect language, so the code is just the configured language
        (or ``None`` for ``auto``) — the same value the caller passed in.
        """
        try:
            text = transcribe(self.model, audio, language=language)
        except Exception as exc:
            # Never silently turn an inference failure into "no speech" on the
            # REST path; process() emits TranscriptionFailure, REST has no such
            # channel, so at minimum leave a diagnostic in the logs.
            logger.warning("FireRedASR2 transcription failed: %s", exc)
            text = None
        if not text:
            return None, None
        return text, None if language in (None, "auto") else language

    def process(self, vad_audio: STTIn) -> Iterator[STTOut]:
        audio = np.asarray(vad_audio.audio, dtype=np.float32)
        max_samples = int(self.max_utterance_s * SAMPLE_RATE)
        if audio.size > max_samples:
            logger.warning(
                "FireRed-ASR2: truncating %.1f s segment to max_utterance_s=%.1f s",
                audio.size / SAMPLE_RATE,
                self.max_utterance_s,
            )
            audio = audio[:max_samples]

        started_at_s = perf_counter()
        try:
            with self.monitor.trace(
                "STT",
                self.model_name,
                input={"mode": vad_audio.mode, "language": self.language},
            ) as rec:
                text = transcribe(self.model, audio, language=self.language)
                rec.set_output(text=text, text_length=len(text))
        except Exception as exc:
            if vad_audio.mode == "progressive":
                # A failed progressive guess must never end the turn for the client.
                logger.warning("FireRed-ASR2 progressive transcription failed: %s", exc)
                return
            yield TranscriptionFailure(
                message=f"STT failed: {type(exc).__name__}: {exc}",
                turn_id=vad_audio.turn_id,
                turn_revision=vad_audio.turn_revision,
                speech_stopped_at_s=vad_audio.speech_end_at_s,
            )
            return

        if not text:
            # Noise that VAD mistook for speech: emit nothing rather than
            # trigger an LLM turn on an empty transcript.
            return

        if vad_audio.mode == "progressive":
            yield PartialTranscription(
                text=text,
                turn_id=vad_audio.turn_id,
                turn_revision=vad_audio.turn_revision,
            )
            return

        self._record_final_stt(vad_audio, perf_counter() - started_at_s)
        yield Transcription(
            text=text,
            language_code=None if self.language == "auto" else self.language,
            turn_id=vad_audio.turn_id,
            turn_revision=vad_audio.turn_revision,
            speech_stopped_at_s=vad_audio.speech_end_at_s,
        )
