from dataclasses import dataclass, field


@dataclass
class FireRedTTS3HandlerArguments:
    firered_tts3_model_name: str = field(
        default="FireRedTeam/FireRedTTS3",
        metadata={
            "help": "Local directory of the FireRedTTS3-Base weights. There is no pip package: "
            "put the official checkout on PYTHONPATH per the handler's ImportError hint. "
            "Default is the Hugging Face repo ID 'FireRedTeam/FireRedTTS3'."
        },
    )
    firered_tts3_device: str = field(
        default="auto",
        metadata={"help": "The device type on which the model will run. Default is 'auto'."},
    )
    firered_tts3_use_half: bool = field(
        default=True,
        metadata={
            "help": "Autocast generation to bf16. Base weights are stored fp32 (11.4 GB); "
            "half precision is required to fit consumer GPUs. Default is True."
        },
    )
    firered_tts3_ref_audio: str | None = field(
        default=None,
        metadata={
            "help": "Path to the reference voice for zero-shot cloning. Required for synthesis."
        },
    )
    firered_tts3_ref_text: str | None = field(
        default=None,
        metadata={
            "help": "Verbatim transcript of the reference audio. Recommended for cloning quality."
        },
    )
    firered_tts3_language: str = field(
        default="zh",
        metadata={
            "help": "Language tag passed to the model. Default is 'zh'."
        },
    )
    firered_tts3_language_detect: bool = field(
        default=False,
        metadata={
            "help": "Let the model detect the language per utterance instead of forcing "
            "firered_tts3_language (fasttext is unavailable on some platforms). Default is False."
        },
    )
    firered_tts3_text_normalize: bool = field(
        default=True,
        metadata={
            "help": "Run the official text frontend (clean + text normalization) before synthesis. "
            "Default is True."
        },
    )
    firered_tts3_n_timesteps: int = field(
        default=10,
        metadata={
            "help": "Diffusion/flow-matching sampling steps for generate_tts. Official default 10."
        },
    )
    firered_tts3_inference_cfg: float = field(
        default=2.0,
        metadata={
            "help": "Classifier-free guidance scale for generate_tts. Official default 2.0."
        },
    )
    firered_tts3_seed: int = field(
        default=1234,
        metadata={"help": "Random seed for deterministic synthesis. Official default 1234."},
    )
