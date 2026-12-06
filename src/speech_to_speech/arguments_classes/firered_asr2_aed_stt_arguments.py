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
class FireRedASR2AEDSTTHandlerArguments(HotwordSupportMixin):
    # ---- 模型/设备切换（必须重启）----
    firered_asr2_aed_model_name: str = field(
        default="FireRedTeam/FireRedASR2-AED",
        metadata=_meta(
            help="Local directory of the FireRedASR2-AED weights (model.pth.tar + cmvn.ark). There is no pip package: install the source checkout per the handler's ImportError hint. Default is the Hugging Face repo ID 'FireRedTeam/FireRedASR2-AED'.",
            hot=False, apply="restart",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    firered_asr2_aed_device: str = field(
        default="auto",
        metadata=_meta(
            help="The device type on which the model will run. Default is 'auto'.",
            hot=False, apply="restart",
            ui_hints={"widget": "select", "advanced": False},
            choices=("auto", "cuda", "cpu"),
        ),
    )
    firered_asr2_aed_use_half: bool = field(
        default=True,
        metadata=_meta(
            help="Run the AED encoder/decoder in fp16. The official sample uses fp32; if half precision degrades accuracy, set this to False. Default is True.",
            hot=False, apply="restart",
            ui_hints={"widget": "switch", "advanced": True},
        ),
    )

    # ---- 推理/解码参数（热改生效）----
    firered_asr2_aed_language: str = field(
        default="zh",
        metadata=_meta(
            help="Label reported with transcriptions. The model itself has no language switch (Mandarin/dialects/English/code-switching are native); 'auto' reports None. Default is 'zh'.",
            hot=True, apply="handler",
            ui_hints={"widget": "input", "advanced": False},
        ),
    )
    firered_asr2_aed_max_utterance_s: float = field(
        default=30.0,
        metadata=_meta(
            help="Truncate a VAD segment to this many seconds before inference (the official AED limit is 60s). Default is 30.0.",
            hot=True, apply="handler",
            ui_hints={"widget": "number", "advanced": True},
            min=1.0, max=60.0,
        ),
    )
