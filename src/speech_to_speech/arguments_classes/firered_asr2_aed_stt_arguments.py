from dataclasses import dataclass, field


@dataclass
class FireRedASR2AEDSTTHandlerArguments:
    firered_asr2_aed_model_name: str = field(
        default="FireRedTeam/FireRedASR2-AED",
        metadata={
            "help": "Local directory of the FireRedASR2-AED weights (model.pth.tar + cmvn.ark). "
            "There is no pip package: install the source checkout per the handler's ImportError hint. "
            "Default is the Hugging Face repo ID 'FireRedTeam/FireRedASR2-AED'."
        },
    )
    firered_asr2_aed_device: str = field(
        default="auto",
        metadata={"help": "The device type on which the model will run. Default is 'auto'."},
    )
    firered_asr2_aed_use_half: bool = field(
        default=True,
        metadata={
            "help": "Run the AED encoder/decoder in fp16. The official sample uses fp32; "
            "if half precision degrades accuracy, set this to False. Default is True."
        },
    )
    firered_asr2_aed_language: str = field(
        default="zh",
        metadata={
            "help": "Label reported with transcriptions. The model itself has no language "
            "switch (Mandarin/dialects/English/code-switching are native); 'auto' reports None. "
            "Default is 'zh'."
        },
    )
    firered_asr2_aed_max_utterance_s: float = field(
        default=30.0,
        metadata={
            "help": "Truncate a VAD segment to this many seconds before inference "
            "(the official AED limit is 60s). Default is 30.0."
        },
    )
