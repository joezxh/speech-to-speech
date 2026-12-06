"""ZeroGPU 共享模型 worker arguments — STT / LLM / TTS 共用。

ZeroGPU 是远程 worker，几乎所有参数都可热改（重建 client 或热传参即可）。
但 model_name/backend 标识需要重启 worker 侧模型加载。
"""

from dataclasses import dataclass, field

from speech_to_speech.arguments_classes.language_model_base_arguments import LanguageModelBaseArguments


def _meta(**overrides):
    defaults = {
        "help": "", "hot_reloadable": False, "apply_target": "restart",
        "scope": "per-unit", "ui_hints": {"widget": "input", "advanced": False},
    }
    defaults.update(overrides)
    if "hot" in overrides: defaults["hot_reloadable"] = overrides["hot"]
    if "apply" in overrides: defaults["apply_target"] = overrides["apply"]
    return defaults


@dataclass
class ZeroGPUSTTArguments:
    zerogpu_stt_model_name: str = field(
        default="nvidia/parakeet-tdt-0.6b-v3",
        metadata=_meta(help="Parakeet model loaded by ZeroGPU worker.",
                        hot=False, apply="restart", ui_hints={"widget": "input", "advanced": False}),
    )


@dataclass
class ZeroGPULLMArguments(LanguageModelBaseArguments):
    """ZeroGPU LLM — 继承基类，仅覆盖 compact_history 默认（不支持背景压缩）。"""

    compact_history: bool = field(
        default=False,
        metadata=_meta(help="Background compaction not supported by ZeroGPU backend.",
                        hot=True, apply="handler", ui_hints={"widget": "switch", "advanced": True}),
    )
    stream_batch_sentences: int = field(
        default=1,
        metadata={
            "help": "Sentences per streamed batch.",
            "min": 1, "max": 20,
            "hot_reloadable": True, "apply_target": "handler",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    zerogpu_llm_gen_max_new_tokens: int = field(
        default=128,
        metadata={
            "help": "Max tokens per ZeroGPU completion.",
            "min": 1, "max": 4096,
            "hot_reloadable": True, "apply_target": "handler",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    zerogpu_llm_gen_do_sample: bool = field(
        default=False,
        metadata=_meta(help="Enable sampling.",
                        hot=True, apply="handler", ui_hints={"widget": "switch", "advanced": True}),
    )


@dataclass
class ZeroGPUTTSArguments:
    zerogpu_tts_backend: str | None = field(
        default=None,
        metadata=_meta(help="Native TTS backend selected by ZeroGPU worker (qwen3 / kokoro).",
                        hot=False, apply="restart", ui_hints={"widget": "select", "advanced": True}),
    )
    zerogpu_tts_model_name: str | None = field(
        default=None,
        metadata=_meta(help="Must match model initialized in worker. Defaults to worker's model.",
                        hot=False, apply="restart", ui_hints={"widget": "input", "advanced": True}),
    )
    zerogpu_tts_voice: str | None = field(
        default=None,
        metadata=_meta(help="Voice ID understood by selected TTS backend.",
                        hot=True, apply="handler", ui_hints={"widget": "input", "advanced": False}),
    )
    zerogpu_tts_language: str | None = field(
        default=None,
        metadata=_meta(help="Speech language. Defaults to selected backend's language.",
                        hot=True, apply="handler", ui_hints={"widget": "select", "advanced": True}),
    )
