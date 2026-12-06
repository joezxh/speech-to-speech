from dataclasses import dataclass, field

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
class VoxCPMTTSHandlerArguments(PronunciationSupportMixin):
    voxcpm_tts_model_name: str = field(
        default="openbmb/VoxCPM2",
        metadata=_meta(
            help=(
                "VoxCPM checkpoint to use (HuggingFace Hub ID or local path). "
                "Options: 'openbmb/VoxCPM2' (2B, 48 kHz), 'openbmb/VoxCPM1.5' (~0.8B, 44.1 kHz), "
                "'openbmb/VoxCPM-0.5B' (~0.5B, 16 kHz). Default is 'openbmb/VoxCPM2'."
            ),
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    voxcpm_tts_device: str = field(
        default="auto",
        metadata=_meta(
            help="Device for VoxCPM inference: 'auto', 'cuda', 'mps' or 'cpu'. Default is 'auto'.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    voxcpm_tts_dtype: str = field(
        default="auto",
        metadata=_meta(
            help="Data type for VoxCPM inference. Options: 'auto', 'float16', 'bfloat16', 'float32'. Default is 'auto'.",
            hot=False, apply="restart",
            choices=("auto", "float16", "bfloat16", "float32"),
            ui_hints={"widget": "select", "advanced": True},
        ),
    )
    voxcpm_tts_cfg_value: float = field(
        default=2.0,
        metadata=_meta(
            help="Classifier-free guidance scale for VoxCPM. Official range is 1.0-3.0. Default is 2.0.",
            hot=True, apply="handler",
            min=1.0, max=3.0,
            ui_hints={"widget": "slider", "advanced": True},
        ),
    )
    voxcpm_tts_inference_timesteps: int = field(
        default=10,
        metadata=_meta(
            help="Diffusion sampling steps for VoxCPM. Range is 1-100. Default is 10.",
            hot=True, apply="handler",
            min=1, max=100,
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
    voxcpm_tts_normalize: bool = field(
        default=True,
        metadata=_meta(
            help="Apply VoxCPM text normalization before synthesis. Default is true.",
            hot=True, apply="handler",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    voxcpm_tts_denoise: bool = field(
        default=False,
        metadata=_meta(
            help="Enable VoxCPM sampling-time denoising. Default is false.",
            hot=True, apply="handler",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    voxcpm_tts_load_denoiser: bool = field(
        default=False,
        metadata=_meta(
            help="Load the VoxCPM denoiser at startup (extra VRAM). Default is false.",
            hot=False, apply="restart",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    voxcpm_tts_seed: int | None = field(
        default=None,
        metadata=_meta(
            help="Optional random seed for reproducible VoxCPM sampling. Default is unset.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
    voxcpm_tts_ref_audio: str | None = field(
        default=None,
        metadata=_meta(
            help="Optional reference audio path for VoxCPM voice cloning / voice design.",
            hot=False, apply="module",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    voxcpm_tts_prompt_text: str | None = field(
        default=None,
        metadata=_meta(
            help="Transcript of the reference audio. Requires voxcpm_tts_ref_audio.",
            hot=False, apply="module",
            ui_hints={"widget": "textarea", "advanced": True},
        ),
    )
    voxcpm_tts_streaming: bool = field(
        default=True,
        metadata=_meta(
            help="Stream VoxCPM audio chunks while synthesizing. Default is true.",
            hot=False, apply="restart",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
