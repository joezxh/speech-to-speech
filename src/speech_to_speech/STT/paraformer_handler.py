from __future__ import annotations

import logging
from time import perf_counter
from typing import Any, Iterator, Optional

import numpy as np
import torch

from speech_to_speech.pipeline.console import console
from speech_to_speech.pipeline.handler_types import STTIn, STTOut
from speech_to_speech.pipeline.messages import PartialTranscription, Transcription
from speech_to_speech.STT.base_stt_handler import BaseSTTHandler
from speech_to_speech.utils.model_monitor import _truncate, audio_summary
from speech_to_speech.utils.utils import TORCH_DEVICES, resolve_device

logger = logging.getLogger(__name__)


class ParaformerSTTHandler(BaseSTTHandler):
    """
    Handles the Speech To Text generation using a Paraformer model.
    The default for this model is set to Chinese.
    This model was contributed by @wuhongsheng.
    """

    def setup(
        self,
        model_name: str = "paraformer-zh",
        device: str = "cuda",
        gen_kwargs: dict[str, Any] = {},
        # P2 HotwordSupportMixin 字段（可选，默认 None 表示不生效）
        hotwords: Optional[list[str] | str] = None,
        instruction: Optional[str] = None,
    ) -> None:
        logger.info("Loading Paraformer STT model: %s", model_name)
        if len(model_name.split("/")) > 1:
            model_name = model_name.split("/")[-1]
        self.language = model_name.split("-")[1] if "-" in model_name else "zh"
        self.device = resolve_device(device, TORCH_DEVICES, "Paraformer STT")
        self.model_name = model_name

        # P2: 热词 / 指令（Paraformer 无原生热词支持，暂存字段但 warn）
        self.hotwords = self._load_hotwords(hotwords)
        self.instruction = instruction.strip() if instruction else None
        if self.hotwords:
            logger.debug("%s: hotwords set but backend has no native hotword support", self.__class__.__name__)
        if self.instruction:
            logger.debug("%s: instruction set but backend has no native instruction support", self.__class__.__name__)
        try:
            from funasr import AutoModel
        except ModuleNotFoundError as exc:
            raise ModuleNotFoundError(
                "Paraformer STT requires the optional 'paraformer' extra. "
                "Install it with `pip install speech-to-speech[paraformer]`."
            ) from exc
        self.model = AutoModel(model=model_name, device=self.device)
        try:
            self.warmup()
        except Exception:
            logger.warning(
                "%s warmup failed; handler construction continues",
                self.__class__.__name__,
                exc_info=True,
            )

    def warmup(self) -> None:
        logger.info(f"Warming up {self.__class__.__name__}")

        # 2 warmup steps for no compile or compile mode with CUDA graphs capture
        n_steps = 1
        dummy_input = np.array([0] * 512, dtype=np.float32)
        with self.monitor.trace("STT", self.model_name, input={"warmup": True}):
            for _ in range(n_steps):
                _ = self.model.generate(dummy_input)[0]["text"].strip().replace(" ", "")

    def process(self, vad_audio: STTIn) -> Iterator[STTOut]:
        logger.debug("infering paraformer...")

        started_at_s = perf_counter()
        audio = getattr(vad_audio, "audio", None)
        with self.monitor.trace(
            "STT",
            self.model_name,
            input={
                "mode": getattr(vad_audio, "mode", None),
                "language": self.language,
                "audio": audio_summary(audio) if audio is not None else {},
            },
        ) as rec:
            pred_text = self.model.generate(vad_audio.audio)[0]["text"].strip().replace(" ", "")
            # Same idea as ChatTTSHandler: MPS cache clear only on Apple Silicon.
            if self.device == "mps":
                torch.mps.empty_cache()
            rec.set_output(text=_truncate(pred_text), text_length=len(pred_text))

        logger.debug("finished paraformer inference")
        console.print(f"[yellow]USER: {pred_text}")

        if vad_audio.mode == "progressive":
            yield PartialTranscription(
                text=pred_text,
                turn_id=vad_audio.turn_id,
                turn_revision=vad_audio.turn_revision,
            )
            return

        self._record_final_stt(vad_audio, perf_counter() - started_at_s)
        yield Transcription(
            text=pred_text,
            language_code=self.language,
            turn_id=vad_audio.turn_id,
            turn_revision=vad_audio.turn_revision,
            speech_stopped_at_s=vad_audio.speech_end_at_s,
        )
