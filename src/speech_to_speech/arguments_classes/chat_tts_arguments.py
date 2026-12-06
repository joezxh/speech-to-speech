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
class ChatTTSHandlerArguments(PronunciationSupportMixin):
    chat_tts_stream: bool = field(
        default=True,
        metadata=_meta(
            help="The tts mode is stream Default is 'stream'.",
            hot=False, apply="restart",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    chat_tts_device: str = field(
        default="auto",
        metadata=_meta(
            help="The device to be used for speech synthesis: 'auto' (ChatTTS picks CUDA/NPU, else CPU), "
                 "'cuda', 'npu', 'mps', or 'cpu'. Default is 'auto'.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    chat_tts_chunk_size: int = field(
        default=512,
        metadata=_meta(
            help="Sets the size of the audio data chunk processed per cycle, balancing playback latency and CPU load.. Default is 512。.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
        ),
    )
