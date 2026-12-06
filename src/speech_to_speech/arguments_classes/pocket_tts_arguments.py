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
class PocketTTSHandlerArguments(PronunciationSupportMixin):
    pocket_tts_device: str = field(
        default="cpu",
        metadata=_meta(
            help="The device type on which the Pocket TTS model will run. Options: 'auto' (first available of CUDA, NPU, XPU, MPS, CPU), 'cuda', 'npu', 'xpu', 'mps', or 'cpu'. Default is 'cpu'.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    pocket_tts_voice: str = field(
        default="jean",
        metadata=_meta(
            help="Voice to use for Pocket TTS. Can be a preset name ('alba', 'marius', 'javert', 'jean', 'fantine', 'cosette', 'eponine', 'azelma'), a local audio file path, or a HuggingFace path like 'hf://kyutai/tts-voices/...'. Default is 'jean'.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    pocket_tts_sample_rate: int = field(
        default=16000,
        metadata=_meta(
            help="Output sample rate in Hz for Pocket TTS. Pocket TTS uses 24kHz internally but will be resampled to this rate to match the audio output. Default is 16000 to match the pipeline's audio streamer.",
            hot=False, apply="restart",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
    pocket_tts_blocksize: int = field(
        default=512,
        metadata=_meta(
            help="Size of audio blocks to yield for streaming in Pocket TTS. Default is 512.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
    pocket_tts_max_tokens: int = field(
        default=50,
        metadata=_meta(
            help="Maximum number of tokens to generate per sentence in Pocket TTS. Default is 50.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
    pocket_tts_language: str = field(
        default="english",
        metadata=_meta(
            help="PocketTTS language/model configuration to load.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    pocket_tts_model_name: str | None = field(
        default=None,
        metadata=_meta(
            help="Optional Farsi model selection. Use 'mehdi-hf/pocket-tts-farsi-v2' for Persian with automatic phoneme conversion. Overrides pocket_tts_language.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    pocket_tts_temperature: float | None = field(
        default=None,
        metadata=_meta(
            help="Sampling temperature. Uses the model config default when unset, 0.3 for Farsi v2.",
            hot=True, apply="handler",
            ui_hints={"widget": "slider", "advanced": True},
        ),
    )
    pocket_tts_eos_threshold: float | None = field(
        default=None,
        metadata=_meta(
            help="End-of-speech threshold. Defaults to -2 for Farsi v2 and the Pocket TTS default for other models.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
