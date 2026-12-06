from dataclasses import dataclass, field
from typing import Literal, Optional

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
class OmniVoiceTTSHandlerArguments(PronunciationSupportMixin):
    omnivoice_model_name: str = field(
        default="k2-fsa/OmniVoice",
        metadata=_meta(
            help="OmniVoice Hugging Face model ID or local path. Default is 'k2-fsa/OmniVoice'.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    omnivoice_device: str = field(
        default="auto",
        metadata=_meta(
            help="Device passed to OmniVoice: 'auto', 'cuda', 'cuda:0', 'npu', 'xpu', 'mps', or 'cpu'. Default is 'auto'.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    omnivoice_dtype: Literal["float16", "bfloat16", "float32"] = field(
        default="float16",
        metadata=_meta(
            help="Torch dtype for OmniVoice inference: 'float16', 'bfloat16', or 'float32'. Default is 'float16'.",
            hot=False, apply="restart",
            choices=("float16", "bfloat16", "float32"),
            ui_hints={"widget": "select", "advanced": True},
        ),
    )
    omnivoice_ref_audio: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Reference audio path for voice cloning. Requires --omnivoice_ref_text.",
            hot=False, apply="module",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    omnivoice_ref_text: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Transcript of --omnivoice_ref_audio for voice cloning.",
            hot=False, apply="module",
            ui_hints={"widget": "textarea", "advanced": False},
        ),
    )
    omnivoice_voice_clone_prompt: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Saved OmniVoice VoiceClonePrompt path. Replaces --omnivoice_ref_audio and --omnivoice_ref_text.",
            hot=False, apply="module",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    omnivoice_ref_voices_dir: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Directory of per-language references named <language>.wav with a matching <language>.txt "
                 "transcript (e.g. fr.wav + fr.txt). Each utterance clones the reference for its language (exact code, "
                 "then base language) and falls back to the default voice.",
            hot=False, apply="module",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    omnivoice_instruct: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Voice-design instruction. Leave unset for auto voice or voice cloning.",
            hot=True, apply="handler",
            ui_hints={"widget": "textarea", "advanced": True},
        ),
    )
    omnivoice_language: Optional[str] = field(
        default=None,
        metadata=_meta(
            help="Optional target language name or code. When unset, the per-utterance pipeline language is used.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    omnivoice_num_steps: int = field(
        default=32,
        metadata=_meta(
            help="Number of OmniVoice diffusion decoding steps. Default is 32.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
    omnivoice_speed: float = field(
        default=1.0,
        metadata=_meta(
            help="Speaking-speed factor (>1 faster, <1 slower). Default is 1.0.",
            hot=True, apply="handler",
            ui_hints={"widget": "slider", "advanced": False},
        ),
    )
    omnivoice_blocksize: int = field(
        default=512,
        metadata=_meta(
            help="Audio output block size in 16 kHz samples. Default is 512.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
