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
class Drama3TTSHandlerArguments(PronunciationSupportMixin):
    drama3_base_url: str = field(
        default="http://localhost:8000/v1",
        metadata=_meta(
            help="SGLang Omni server URL, including /v1, serving Fish Audio Drama-3.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    drama3_api_key: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Optional bearer token. Defaults to DRAMA3_API_KEY.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    drama3_model: str = field(
        default="fishaudio/drama-3",
        metadata=_meta(
            help="Drama-3 model identifier served by SGLang Omni.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    drama3_ref_audio: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Local reference audio file for voice cloning. Requires --drama3_ref_text.",
            hot=False, apply="module",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    drama3_ref_text: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Transcript of --drama3_ref_audio.",
            hot=False, apply="module",
            ui_hints={"widget": "textarea", "advanced": False},
        ),
    )
    drama3_timeout: float = field(
        default=300.0,
        metadata=_meta(
            help="Total timeout in seconds for each speech request, including startup warmup.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
    drama3_blocksize: int = field(
        default=512,
        metadata=_meta(
            help="Pipeline output chunk size in 16 kHz samples.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
    drama3_gen_temperature: float = field(
        default=1.0,
        metadata=_meta(
            help="Drama-3 sampling temperature.",
            hot=True, apply="handler",
            ui_hints={"widget": "slider", "advanced": False},
        ),
    )
    drama3_gen_top_p: float = field(
        default=0.9,
        metadata=_meta(
            help="Drama-3 nucleus sampling probability.",
            hot=True, apply="handler",
            ui_hints={"widget": "slider", "advanced": False},
        ),
    )
    drama3_gen_top_k: int = field(
        default=4097,
        metadata=_meta(
            help="Sampling candidate count. The default retains every semantic code, matching the official Space.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
