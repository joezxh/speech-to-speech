from dataclasses import dataclass, field


def _meta(**overrides):
    """P0 metadata 辅助：合并 help + P0 新字段，避免每个 field 里写重复结构。

    用法：field(default=X, metadata=_meta(help="...", hot=True, scope="per-unit", apply="handler"))
    """
    defaults = {
        "help": "",
        "hot_reloadable": False,
        "apply_target": "restart",
        "scope": "per-unit",
        "ui_hints": {"widget": "input", "advanced": False},
    }
    defaults.update(overrides)
    # 从便捷写法展开
    if "hot" in overrides:
        defaults["hot_reloadable"] = overrides["hot"]
    if "apply" in overrides:
        defaults["apply_target"] = overrides["apply"]
    return defaults


@dataclass
class VADHandlerArguments:
    # ---- backend selector（切换后端必须重启）----
    vad: str = field(
        default="silero",
        metadata={
            "choices": ("silero", "firered"),
            "help": "Voice activity detector. Default is silero. firered requires the optional "
            "fireredvad extra and --vad_firered_model_dir pointing at Stream-VAD weights.",
            "hot_reloadable": False, "apply_target": "restart", "scope": "global",
            "ui_hints": {"widget": "select", "advanced": False},
        },
    )
    vad_firered_model_dir: str | None = field(
        default=None,
        metadata=_meta(
            help="Directory of FireRed Stream-VAD weights (contains cmvn.ark). Required when --vad firered.",
            hot=False, apply="restart", ui_hints={"widget": "input", "advanced": True},
        ),
    )
    vad_firered_use_gpu: bool = field(
        default=False,
        metadata=_meta(help="Run FireRedVAD on GPU. Default is False.",
                        hot=False, apply="restart", ui_hints={"widget": "switch", "advanced": True}),
    )

    # ---- 核心阈值（均可热改）----
    thresh: float = field(
        default=0.6,
        metadata={
            "help": "Speech probability threshold. Higher values require higher confidence. Range 0–1.",
            "min": 0.0, "max": 1.0,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "slider", "advanced": False},
        },
    )
    sample_rate: int = field(
        default=16000,
        metadata=_meta(help="Audio sample rate in Hz. Default 16000.",
                        hot=False, apply="restart", ui_hints={"widget": "number", "advanced": True}),
    )
    min_silence_ms: int = field(
        default=64,
        metadata={
            "help": "Min silence (ms) to split speech segments.",
            "min": 0, "max": 5000,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": False},
        },
    )
    min_speech_ms: int = field(
        default=384,
        metadata={
            "help": "Min speech (ms) to count as valid segment.",
            "min": 0, "max": 10000,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": False},
        },
    )
    barge_in_ms: int = field(
        default=0,
        metadata={
            "help": "min_speech_ms during assistant playback for barge-in. 0 = use min_speech_ms.",
            "min": 0, "max": 10000,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    min_speech_continuation_ms: int = field(
        default=192,
        metadata={
            "help": "Hysteresis threshold (ms) for soft-ended turn continuation.",
            "min": 0, "max": 10000,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    confident_thresh: float = field(
        default=0.9,
        metadata={
            "help": "Speech prob for confident speech; used with min_confident_speech_ms. Silero only.",
            "min": 0.0, "max": 1.0,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "slider", "advanced": True},
        },
    )
    min_confident_speech_ms: int = field(
        default=0,
        metadata={
            "help": "Min confident speech (ms) for new turn scoring. 0 = plain min_speech_ms rule.",
            "min": 0, "max": 10000,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    idle_after_s: float = field(
        default=0.0,
        metadata={
            "help": "Seconds of inactivity before applying idle_* thresholds. 0 = disabled.",
            "min": 0.0, "max": 600.0,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    idle_min_speech_ms: int = field(
        default=0,
        metadata={
            "help": "min_speech_ms after idle_after_s. 0 = keep min_speech_ms.",
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    idle_min_confident_speech_ms: int = field(
        default=0,
        metadata={
            "help": "min_confident_speech_ms after idle_after_s.",
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    max_speech_ms: float = field(
        default=float("inf"),
        metadata={
            "help": "Max continuous speech (ms) before force-split. Default infinite.",
            "min": 0.0,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    speech_pad_ms: int = field(
        default=500,
        metadata={
            "help": "Pre-roll audio (ms) kept before detected speech.",
            "min": 0, "max": 5000,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    audio_enhancement: bool = field(
        default=False,
        metadata=_meta(help="Enable noise reduction and equalization. Default False.",
                        hot=False, apply="handler", scope="per-unit",
                        ui_hints={"widget": "switch", "advanced": True}),
    )
    enable_realtime_transcription: bool = field(
        default=False,
        metadata=_meta(help="Enable progressive audio release for live transcription.",
                        hot=False, apply="handler", scope="per-unit",
                        ui_hints={"widget": "switch", "advanced": True}),
    )
    realtime_processing_pause: float = field(
        default=0.5,
        metadata={
            "help": "Interval (s) for progressive audio chunks during speech.",
            "min": 0.01, "max": 5.0,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    speculative_reopen_ms: int = field(
        default=800,
        metadata={
            "help": "Output grace (ms) when Smart Turn disabled or reports complete.",
            "min": 0,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    unanswered_reopen_ms: int = field(
        default=7000,
        metadata={
            "help": "Streamed-audio time limit (ms) for reopening a soft-ended turn.",
            "min": 0,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    short_segment_merge_ms: int = field(
        default=0,
        metadata={
            "help": "Hold and stitch adjacent short segments (ms) before discarding. 0 = disabled.",
            "min": 0,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )

    # ---- Smart Turn（全部可热改）----
    smart_turn: bool = field(
        default=True,
        metadata=_meta(help="Use Smart Turn v3.2 for speculative turn handling.",
                        hot=True, apply="handler", scope="per-unit",
                        ui_hints={"widget": "switch", "advanced": False}),
    )
    smart_turn_model_path: str | None = field(
        default=None,
        metadata=_meta(help="Optional local Smart Turn ONNX model path. Downloads default when unset.",
                        hot=False, apply="restart", ui_hints={"widget": "input", "advanced": True}),
    )
    smart_turn_threshold: float = field(
        default=0.5,
        metadata={
            "help": "Smart Turn completion probability threshold.",
            "min": 0.0, "max": 1.0,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "slider", "advanced": True},
        },
    )
    smart_turn_max_wait_ms: int = field(
        default=2000,
        metadata={
            "help": "Output grace (ms) when Smart Turn reports incomplete.",
            "min": 0,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    smart_turn_incomplete_delay_ms: int = field(
        default=600,
        metadata={
            "help": "Extra delay (ms) before processing final speech when Smart Turn incomplete.",
            "min": 0,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    smart_turn_cpu_count: int = field(
        default=1,
        metadata={
            "help": "CPU threads per Smart Turn inference.",
            "min": 1, "max": 64,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    barge_in_min_confident_speech_ms: int = field(
        default=0,
        metadata={
            "help": "min_confident_speech_ms during playback. Requires min_confident_speech_ms > 0.",
            "min": 0,
            "hot_reloadable": True, "apply_target": "handler", "scope": "per-unit",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
