"""Optional Wav2Vec2 speech-to-viseme stage arguments."""

from dataclasses import dataclass, field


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
class Wav2Vec2STVHandlerArguments:
    enable_visemes: bool = field(
        default=False,
        metadata=_meta(help="Generate timed visemes for assistant audio.",
                        hot=False, apply="restart", scope="global", ui_hints={"widget": "switch", "advanced": True}),
    )
    stv_model_name: str = field(
        default="bookbot/wav2vec2-ljspeech-gruut",
        metadata=_meta(help="Phoneme-recognition HF checkpoint for visemes.",
                        hot=False, apply="restart", ui_hints={"widget": "input", "advanced": True}),
    )
    stv_device: str = field(
        default="auto",
        metadata={
            "choices": ("auto", "cuda", "cpu", "mps", "xpu", "npu"),
            "help": "Viseme model device.",
            "hot_reloadable": False, "apply_target": "restart",
            "ui_hints": {"widget": "select", "advanced": True},
        },
    )
