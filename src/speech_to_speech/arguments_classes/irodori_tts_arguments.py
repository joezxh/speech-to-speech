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
class IrodoriTTSHandlerArguments(PronunciationSupportMixin):
    irodori_model_name: str = field(
        default="Aratako/Irodori-TTS-v4.1-Small-MF",
        metadata=_meta(
            help="Irodori-TTS Hugging Face repository, or a local model.safetensors path. "
                 "Default is 'Aratako/Irodori-TTS-v4.1-Small-MF', the four-step MeanFlow checkpoint.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    irodori_device: str = field(
        default="auto",
        metadata=_meta(
            help="Device for the model and its codec: 'auto', 'cuda', 'xpu', 'mps', or 'cpu'.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    irodori_caption: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Japanese description of the voice and speaking style, for checkpoints with caption conditioning. "
                 "When neither this nor --irodori_ref_audio is set, a calm young female voice is used.",
            hot=True, apply="handler",
            ui_hints={"widget": "textarea", "advanced": True},
        ),
    )
    irodori_ref_audio: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Reference audio path for zero-shot voice cloning. Can be combined with --irodori_caption.",
            hot=False, apply="module",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    irodori_num_steps: Optional[int] = field(
        default=None,
        metadata=_meta(
            help="Sampling steps. Default is the checkpoint's own: 4 for MeanFlow, 40 for Rectified Flow.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
    irodori_blocksize: int = field(
        default=512,
        metadata=_meta(
            help="Audio output block size in 16 kHz samples. Default is 512.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
