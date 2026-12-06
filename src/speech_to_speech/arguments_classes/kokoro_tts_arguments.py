from dataclasses import dataclass, field
from typing import Optional

from speech_to_speech.arguments_classes.hotword_support import PronunciationSupportMixin


def _meta(**overrides):
    defaults = {
        "help": "",
        "hot_reloadable": False,
        "apply_target": "restart",
        "scope": "per-unit",
        "ui_hints": {"widget": "input", "advanced": False},
    }
    defaults.update(overrides)
    if "hot" in overrides:
        defaults["hot_reloadable"] = overrides["hot"]
    if "apply" in overrides:
        defaults["apply_target"] = overrides["apply"]
    return defaults


@dataclass
class KokoroTTSHandlerArguments(PronunciationSupportMixin):
    kokoro_model_name: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="The Kokoro TTS model to use. Auto-selects based on device: 'mlx-community/Kokoro-82M-bf16' for MPS, 'hexgrad/Kokoro-82M' for CUDA/CPU.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    kokoro_device: str = field(
        default="auto",
        metadata=_meta(
            help="The device to run Kokoro TTS on. Options: 'auto', 'cuda', 'npu', 'mps', 'cpu'. Default is 'auto' (MPS on Mac, otherwise CUDA, then NPU, then CPU).",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    kokoro_voice: str = field(
        default="bm_fable",
        metadata=_meta(
            help="The voice to use for synthesis. See VOICES.md in the Kokoro repo for options. Default is 'bm_fable' (British male).",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    kokoro_lang_code: str = field(
        default="b",
        metadata=_meta(
            help="Language code: 'a' for American English, 'b' for British English, 'j' for Japanese, etc. Default is 'b'.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    kokoro_speed: float = field(
        default=1.0,
        metadata=_meta(
            help="Speech speed multiplier. Values > 1.0 speed up, < 1.0 slow down. Default is 1.0.",
            hot=True, apply="handler",
            ui_hints={"widget": "slider", "advanced": False},
        ),
    )
    kokoro_blocksize: int = field(
        default=512,
        metadata=_meta(
            help="The audio chunk size in samples for streaming output. Default is 512.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
