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
class CosyVoiceTTSHandlerArguments(PronunciationSupportMixin):
    cosyvoice_tts_model_name: str = field(
        default="iic/CosyVoice2-0.5B",
        metadata=_meta(
            help="CosyVoice2 model id (ModelScope, e.g. 'iic/CosyVoice2-0.5B') or a local model directory.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    cosyvoice_tts_device: str = field(
        default="cuda",
        metadata=_meta(
            help="Device for CosyVoice. Default is 'cuda'.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    cosyvoice_tts_speaker: str = field(
        default="中文女",
        metadata=_meta(
            help="Preset CosyVoice2 speaker. One of: 中文女, 中文男, 英文女, 英文男, 日语男.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    cosyvoice_tts_instruct: str = field(
        default="",
        metadata=_meta(
            help="Free-text instruct prompt for dialect/emotion control, e.g. "
                 "'用四川话说这句话' or '用悲伤的语气说'. Empty = neutral preset voice.",
            hot=True, apply="handler",
            ui_hints={"widget": "textarea", "advanced": True},
        ),
    )
    cosyvoice_tts_stream: bool = field(
        default=False,
        metadata=_meta(
            help="Stream CosyVoice output. Default False (non-streaming).",
            hot=False, apply="restart",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    cosyvoice_tts_load_jit: bool = field(
        default=False,
        metadata=_meta(
            help="Load CosyVoice JIT graph. Default False.",
            hot=False, apply="restart",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    cosyvoice_tts_load_trt: bool = field(
        default=False,
        metadata=_meta(
            help="Load CosyVoice TensorRT engine. Default False.",
            hot=False, apply="restart",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    cosyvoice_tts_fp16: bool = field(
        default=True,
        metadata=_meta(
            help="Use fp16 inference for CosyVoice. Default True.",
            hot=False, apply="restart",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    cosyvoice_tts_chunk_size: int = field(
        default=512,
        metadata=_meta(
            help="PCM chunk size (samples) yielded to the pipeline. Default 512 (16 kHz).",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
