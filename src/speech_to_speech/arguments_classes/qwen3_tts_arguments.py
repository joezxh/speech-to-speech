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
class Qwen3TTSHandlerArguments(PronunciationSupportMixin):
    # ---- 模型加载（必须重启）----
    qwen3_tts_model_name: str = field(
        default="Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice",
        metadata=_meta(
            help="HF model ID or local path. On Apple Silicon, Qwen/* maps to mlx-community/*.",
            hot=False, apply="restart", scope="global",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    qwen3_tts_device: str = field(
        default="cuda",
        metadata={
            "choices": ("auto", "cuda", "cpu", "mlx"),
            "help": "Torch backend device. GGML picks its own; mlx-audio auto on Apple Silicon.",
            "hot_reloadable": False, "apply_target": "restart", "scope": "global",
            "ui_hints": {"widget": "select", "advanced": False},
        },
    )
    qwen3_tts_dtype: str = field(
        default="auto",
        metadata={
            "choices": ("auto", "float16", "bfloat16", "float32"),
            "help": "Inference dtype. Default auto.",
            "hot_reloadable": False, "apply_target": "restart", "scope": "global",
            "ui_hints": {"widget": "select", "advanced": True},
        },
    )
    qwen3_tts_attn_implementation: str = field(
        default="eager",
        metadata={
            "choices": ("eager", "flash_attention_2", "sdpa"),
            "help": "Attention implementation. Use 'eager' on Jetson.",
            "hot_reloadable": False, "apply_target": "restart", "scope": "global",
            "ui_hints": {"widget": "select", "advanced": True},
        },
    )
    qwen3_tts_backend: Literal["ggml", "torch"] = field(
        default="ggml",
        metadata={
            "choices": ("ggml", "torch"),
            "help": "Backend on non-macOS. mlx-audio auto on Apple Silicon.",
            "hot_reloadable": False, "apply_target": "restart", "scope": "global",
            "ui_hints": {"widget": "select", "advanced": False},
        },
    )
    qwen3_tts_ggml_quantization: str = field(
        default="BF16",
        metadata={
            "choices": ("BF16", "Q8_0", "Q4_K_M", "F32"),
            "help": "GGUF quantization for GGML backend.",
            "hot_reloadable": False, "apply_target": "restart", "scope": "global",
            "ui_hints": {"widget": "select", "advanced": True},
        },
    )
    qwen3_tts_gguf_talker_path: Optional[str] = field(
        default=None,
        metadata=_meta(help="Local qwentts.cpp talker GGUF path. Pair with gguf_codec_path.",
                        hot=False, apply="restart", ui_hints={"widget": "input", "advanced": True}),
    )
    qwen3_tts_gguf_codec_path: Optional[str] = field(
        default=None,
        metadata=_meta(help="Local qwentts.cpp codec GGUF path. Pair with gguf_talker_path.",
                        hot=False, apply="restart", ui_hints={"widget": "input", "advanced": True}),
    )
    qwen3_tts_ref_cache_dir: Optional[str] = field(
        default=None,
        metadata=_meta(help="Cache dir for GGML voice references (.spk/.rvq). Default cache when unset.",
                        hot=False, apply="restart", ui_hints={"widget": "input", "advanced": True}),
    )

    # ---- 参考音频/文本（voice clone 特征，热改需 rebuild voice）----
    qwen3_tts_ref_audio: Optional[str] = field(
        default=None,
        metadata=_meta(help="Reference audio path for voice cloning.",
                        hot=False, apply="module", ui_hints={"widget": "input", "advanced": True}),
    )
    qwen3_tts_ref_spk: Optional[str] = field(
        default=None,
        metadata=_meta(help="Precomputed qwentts.cpp .spk embedding. Mutually exclusive with ref_audio.",
                        hot=False, apply="module", ui_hints={"widget": "input", "advanced": True}),
    )
    qwen3_tts_ref_rvq: Optional[str] = field(
        default=None,
        metadata=_meta(help="Precomputed qwentts.cpp .rvq codes. Requires ref_spk + ref_text.",
                        hot=False, apply="module", ui_hints={"widget": "input", "advanced": True}),
    )
    qwen3_tts_ref_text: str = field(
        default="I'm confused why some people have super short timelines, yet at the same time are bullish on scaling up reinforcement learning atop LLMs. If we're actually close to a human-like learner, then this whole approach of training on verifiable outcomes.",
        metadata=_meta(help="Transcription of reference audio for voice cloning.",
                        hot=False, apply="module", ui_hints={"widget": "textarea", "advanced": True}),
    )

    # ---- 语音参数（均可热改：推理时读）----
    qwen3_tts_speaker: Optional[str] = field(
        default="Aiden",
        metadata=_meta(help="Speaker name for CustomVoice models. Default 'Aiden'.",
                        hot=True, apply="handler", scope="per-unit",
                        ui_hints={"widget": "input", "advanced": False}),
    )
    qwen3_tts_instruct: Optional[str] = field(
        default=None,
        metadata=_meta(help="Instruction text for VoiceDesign models.",
                        hot=True, apply="handler", scope="per-unit",
                        ui_hints={"widget": "textarea", "advanced": True}),
    )
    qwen3_tts_xvec_only: bool = field(
        default=False,
        metadata=_meta(help="Use x-vector only voice cloning mode.",
                        hot=True, apply="handler", scope="per-unit",
                        ui_hints={"widget": "switch", "advanced": True}),
    )
    qwen3_tts_parity_mode: bool = field(
        default=False,
        metadata=_meta(help="Disable CUDA-graph streaming path for stability.",
                        hot=True, apply="handler", scope="per-unit",
                        ui_hints={"widget": "switch", "advanced": True}),
    )
    qwen3_tts_non_streaming_mode: Optional[bool] = field(
        default=True,
        metadata=_meta(help="Prefill full target text before decode. Default True.",
                        hot=True, apply="handler", scope="per-unit",
                        ui_hints={"widget": "switch", "advanced": True}),
    )
    qwen3_tts_mlx_quantization: Optional[str] = field(
        default="6bit",
        metadata={
            "choices": ("bf16", "4bit", "6bit", "8bit"),
            "help": "MLX quantization on Apple Silicon.",
            "hot_reloadable": False, "apply_target": "restart", "scope": "global",
            "ui_hints": {"widget": "select", "advanced": True},
        },
    )
    qwen3_tts_language: str = field(
        default="auto",
        metadata={
            "choices": ("auto", "zh", "en", "yue", "ja", "ko"),
            "help": "Target language for synthesis.",
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "select", "advanced": False},
        },
    )
    qwen3_tts_streaming_chunk_size: Optional[int] = field(
        default=None,
        metadata={
            "help": "Codec steps per streaming chunk. None = backend default (8/4).",
            "min": 1, "max": 128,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    qwen3_tts_max_new_tokens: int = field(
        default=1536,
        metadata={
            "help": "Max codec tokens per utterance. ≈ 12 tokens/s of audio.",
            "min": 64, "max": 8192,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    qwen3_tts_blocksize: int = field(
        default=512,
        metadata={
            "help": "Audio chunk size (samples) for streaming output.",
            "min": 128, "max": 4096,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
