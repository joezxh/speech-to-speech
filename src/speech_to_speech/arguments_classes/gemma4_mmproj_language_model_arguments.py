"""Gemma4 mmproj audio-enabled DuplexKit backend arguments (W4, spec B).

Inherits every bridge/connection field from
:class:`DuplexKVLanguageModelArguments` and adds the PCM probe chunking
settings used when user speech reaches the LLM stage as raw samples.

Metadata follows the same parser-compatible rule as the parent: only
``help`` is placed at the dataclass field metadata top level.
"""

from dataclasses import dataclass, field

from speech_to_speech.arguments_classes.duplex_kv_language_model_arguments import (
    DuplexKVLanguageModelArguments,
)


@dataclass
class Gemma4MmprojLanguageModelArguments(DuplexKVLanguageModelArguments):
    """DuplexKit bridge with the Gemma4 multimodal projector (mmproj) path."""

    model_name: str = field(
        default="gemma4-mmproj-default",
        metadata={"help": "Placeholder model id for the DuplexKit Gemma4 + mmproj profile."},
    )
    audio_enabled: bool = field(
        default=True,
        metadata={"help": "Push request audio chunks to the bridge via pcm_f32_b64 probes."},
    )
    input_sample_rate: int = field(
        default=24000,
        metadata={"help": "Expected PCM sample rate of the mmproj audio path (Hz)."},
    )
    chunk_ms: int = field(
        default=240,
        metadata={"help": "PCM chunk duration pushed per turn/push_probe call (milliseconds)."},
    )
    audio_open_prefix: str = field(
        default="<|audio|>",
        metadata={
            "help": "Text placeholder for the audio-open token. String placeholder only; "
            "the authoritative template lives in the DuplexKit server profile."
        },
    )
    text_only_fallback: bool = field(
        default=True,
        metadata={"help": "On a bridge mmproj/audio capability error, retry the turn as text-only."},
    )
    stt_enabled: bool = field(
        default=False,
        metadata={
            "help": "Whether this backend performs its own speech-to-text. Default false: "
            "the pipeline STT stage stays independent and the LLM only receives optional PCM probes."
        },
    )
