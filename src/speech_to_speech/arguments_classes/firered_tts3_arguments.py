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
class FireRedTTS3HandlerArguments(PronunciationSupportMixin):
    firered_tts3_model_name: str = field(
        default="FireRedTeam/FireRedTTS3",
        metadata=_meta(
            help="Local directory of the FireRedTTS3-Base weights. There is no pip package: "
                 "put the official checkout on PYTHONPATH per the handler's ImportError hint. "
                 "Default is the Hugging Face repo ID 'FireRedTeam/FireRedTTS3'.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    firered_tts3_device: str = field(
        default="auto",
        metadata=_meta(
            help="The device type on which the model will run. Default is 'auto'.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    firered_tts3_use_half: bool = field(
        default=True,
        metadata=_meta(
            help="Autocast generation to bf16. Base weights are stored fp32 (11.4 GB); "
                 "half precision is required to fit consumer GPUs. Default is True.",
            hot=False, apply="restart",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    firered_tts3_ref_audio: str | None = field(
        default=None,
        metadata=_meta(
            help="Path to the reference voice for zero-shot cloning. Required for synthesis.",
            hot=False, apply="module",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    firered_tts3_ref_text: str | None = field(
        default=None,
        metadata=_meta(
            help="Verbatim transcript of the reference audio. Recommended for cloning quality.",
            hot=False, apply="module",
            ui_hints={"widget": "textarea", "advanced": False},
        ),
    )
    firered_tts3_language: str = field(
        default="zh",
        metadata=_meta(
            help="Language tag passed to the model. Default is 'zh'.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    firered_tts3_language_detect: bool = field(
        default=False,
        metadata=_meta(
            help="Let the model detect the language per utterance instead of forcing "
                 "firered_tts3_language (fasttext is unavailable on some platforms). Default is False.",
            hot=True, apply="handler",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    firered_tts3_text_normalize: bool = field(
        default=True,
        metadata=_meta(
            help="Run the official text frontend (clean + text normalization) before synthesis. "
                 "Default is True.",
            hot=True, apply="handler",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    firered_tts3_n_timesteps: int = field(
        default=10,
        metadata=_meta(
            help="Diffusion/flow-matching sampling steps for generate_tts. Official default 10.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
    firered_tts3_inference_cfg: float = field(
        default=2.0,
        metadata=_meta(
            help="Classifier-free guidance scale for generate_tts. Official default 2.0.",
            hot=True, apply="handler",
            ui_hints={"widget": "slider", "advanced": True},
        ),
    )
    firered_tts3_seed: int = field(
        default=1234,
        metadata=_meta(
            help="Random seed for deterministic synthesis. Official default 1234.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
