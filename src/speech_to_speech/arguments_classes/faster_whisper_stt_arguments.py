from dataclasses import dataclass, field

from speech_to_speech.arguments_classes.hotword_support import HotwordSupportMixin


def _meta(**overrides):
    """P0 metadata 辅助：合并 help + P0 新字段，避免每个 field 里写重复结构。"""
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
class FasterWhisperSTTHandlerArguments(HotwordSupportMixin):
    # ---- 模型/设备切换（必须重启）----
    faster_whisper_stt_model_name: str = field(
        default="tiny.en",
        metadata=_meta(
            help=(
                "The pretrained Faster Whisper model to use.\n"
                "            One of ('tiny', 'tiny.en', 'base', 'base.en', 'small', 'small.en', "
                "'distil-small.en', 'medium', 'medium.en', 'distil-medium.en', 'large-v1', 'large-v2', "
                "'large-v3', 'large', 'distil-large-v2', 'distil-large-v3').\n"
                "            Default is 'small'."
            ),
            hot=False, apply="restart",
            ui_hints={"widget": "select", "advanced": False},
            choices=("tiny", "tiny.en", "base", "base.en", "small", "small.en",
                     "distil-small.en", "medium", "medium.en", "distil-medium.en",
                     "large-v1", "large-v2", "large-v3", "large",
                     "distil-large-v2", "distil-large-v3"),
        ),
    )
    faster_whisper_stt_device: str = field(
        default="auto",
        metadata=_meta(
            help="The device type on which the model will run. One of ('cpu', 'cuda', 'auto'). Default is 'auto'.",
            hot=False, apply="restart",
            ui_hints={"widget": "select", "advanced": False},
            choices=("auto", "cuda", "cpu"),
        ),
    )
    faster_whisper_stt_compute_type: str = field(
        default="auto",
        metadata=_meta(
            help="The data type to use for computation. One of ('default', 'auto', 'int8', 'int8_float32', 'int8_float16', 'int8_bfloat16', 'int16', 'float16', 'float32', 'bfloat16'). Default is 'auto'. Refer to 'https://opennmt.net/CTranslate2/quantization.html#quantize-on-model-loading'",
            hot=False, apply="restart",
            ui_hints={"widget": "select", "advanced": True},
            choices=("default", "auto", "int8", "int8_float32", "int8_float16",
                     "int8_bfloat16", "int16", "float16", "float32", "bfloat16"),
        ),
    )

    # ---- 推理/解码参数（热改生效）----
    faster_whisper_stt_gen_max_new_tokens: int = field(
        default=128,
        metadata=_meta(
            help="The maximum number of new tokens to generate. Default is 128.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
            min=1, max=4096,
        ),
    )
    faster_whisper_stt_gen_beam_size: int = field(
        default=1,
        metadata=_meta(
            help="The number of beams for beam search. Default is 1, implying greedy decoding.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": False},
            min=1, max=16,
        ),
    )
    faster_whisper_stt_gen_return_timestamps: bool = field(
        default=False,
        metadata=_meta(
            help="Whether to return timestamps with transcriptions. Default is False.",
            hot=True, apply="handler",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )
    faster_whisper_stt_gen_task: str = field(
        default="transcribe",
        metadata=_meta(
            help="The task to perform, typically 'transcribe' for transcription. Default is 'transcribe'.",
            hot=True, apply="handler",
            ui_hints={"widget": "select", "advanced": True},
            choices=("transcribe", "translate"),
        ),
    )
    faster_whisper_stt_gen_language: str = field(
        default="en",
        metadata=_meta(
            help=(
                "The language of the speech to transcribe. Default is 'en' for English.\n"
                "            Use 'auto' to detect the language of each turn and forward it to "
                "the LLM and TTS.\n"
                "            Auto-detection requires a multilingual checkpoint: an English-only "
                "model such as the\n"
                "            default 'tiny.en' always resolves to English, whatever is requested."
            ),
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
