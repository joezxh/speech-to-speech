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
class PhononTTSHandlerArguments(PronunciationSupportMixin):
    phonon_tts_model_name: str | None = field(
        default="gradium/phonon-31m-en",
        metadata=_meta(
            help="Phonon checkpoint directory, config.json path, or Hugging Face repo ID. Defaults to gradium/phonon-31m-en (public, Apache-2.0).",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    phonon_tts_revision: str | None = field(
        default=None,
        metadata=_meta(
            help="Hugging Face checkpoint revision (branch, tag, or commit).",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    phonon_tts_voice: str | None = field(
        default=None,
        metadata=_meta(
            help="Voice name from the checkpoint. Omit to use the checkpoint's default voice.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    phonon_tts_language: str = field(
        default="en",
        metadata=_meta(
            help="Fixed text normalization language: en, fr, de, es, pt, or none. This does not select a model.",
            hot=True, apply="handler",
            choices=("en", "fr", "de", "es", "pt", "none"),
            ui_hints={"widget": "select", "advanced": False},
        ),
    )
    phonon_tts_quant: str = field(
        default="q8",
        metadata=_meta(
            help="Phonon weight format. Default q8 loads model.q8.gguf; the checkpoint must supply the selected format.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": True},
        ),
    )
    phonon_tts_blocksize: int = field(
        default=512,
        metadata=_meta(
            help="Number of 16 kHz PCM16 samples in each output block. Default 512.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
    phonon_tts_num_threads: int = field(
        default=4,
        metadata=_meta(
            help="Positive CPU thread count for Phonon's process-wide native pool, set before model load. Default 4.",
            hot=False, apply="restart",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
    phonon_tts_max_trailing_silence_ms: int | None = field(
        default=None,
        metadata=_meta(
            help="Opt-in target for each Phonon utterance's quiet tail in milliseconds (minimum 40); at most one second is removed per utterance. Keeps speech and internal pauses; omit to preserve native audio. Try 120 for sentence-streamed speech.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
