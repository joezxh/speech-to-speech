"""本地音频客户端 demo 参数（非 pipeline 运行时参数，不走 BackendSpec）。

这些参数用于 `local-audio` CLI 命令，不属于 pipeline 参数元数据体系。
hot_reloadable 标注仅作参考（本地客户端启动时一次性读取）。
"""

from dataclasses import dataclass, field
from typing import Optional


def _meta(**overrides):
    defaults = {
        "help": "", "hot_reloadable": False, "apply_target": "restart",
        "scope": "global", "ui_hints": {"widget": "input", "advanced": False},
    }
    defaults.update(overrides)
    if "hot" in overrides: defaults["hot_reloadable"] = overrides["hot"]
    if "apply" in overrides: defaults["apply_target"] = overrides["apply"]
    return defaults


@dataclass
class LocalAudioArguments:
    verbose: bool = field(
        default=False,
        metadata=_meta(help="Show backend transcripts, routine logs, tool details, Realtime events.",
                        hot=False, apply="restart", ui_hints={"widget": "switch", "advanced": False}),
    )
    local_audio_tool_module: Optional[str] = field(
        default=None,
        metadata=_meta(help="Importable module defining TOOLS and async execute_tool(name, arguments).",
                        hot=False, apply="restart", ui_hints={"widget": "input", "advanced": True}),
    )
    local_audio_input_device: Optional[int] = field(
        default=None,
        metadata=_meta(help="sounddevice input device index for local command.",
                        hot=False, apply="restart", ui_hints={"widget": "number", "advanced": True}),
    )
    local_audio_output_device: Optional[int] = field(
        default=None,
        metadata=_meta(help="sounddevice output device index for local command.",
                        hot=False, apply="restart", ui_hints={"widget": "number", "advanced": True}),
    )
    local_audio_chunk_size: int = field(
        default=1024,
        metadata={
            "help": "Microphone/speaker callback block size (samples). Default 1024.",
            "min": 128, "max": 4096,
            "hot_reloadable": False, "apply_target": "restart",
            "ui_hints": {"widget": "number", "advanced": True},
        },
    )
    local_audio_playback_buffer_ms: Optional[float] = field(
        default=None,
        metadata=_meta(help="Audio to buffer before local playback (ms). Default 196 for OpenAI TTS.",
                        hot=False, apply="restart", ui_hints={"widget": "number", "advanced": True}),
    )
    local_audio_block_mic_during_playback: bool = field(
        default=False,
        metadata=_meta(help="Pause mic while audio plays. Disabled so barge-in works.",
                        hot=False, apply="restart", ui_hints={"widget": "switch", "advanced": True}),
    )
    local_audio_vad_threshold: Optional[float] = field(
        default=None,
        metadata={
            "help": "Session VAD threshold (0–1) from local client. Defaults to server's --thresh.",
            "min": 0.0, "max": 1.0,
            "hot_reloadable": False, "apply_target": "restart",
            "ui_hints": {"widget": "slider", "advanced": True},
        },
    )
    local_audio_interrupt_response: bool = field(
        default=True,
        metadata=_meta(help="Let user speech cancel active response and clear queued playback.",
                        hot=False, apply="restart", ui_hints={"widget": "switch", "advanced": True}),
    )
    local_audio_echo_cancellation: bool = field(
        default=False,
        metadata=_meta(help="Remove speaker playback from local mic (speaker setup).",
                        hot=False, apply="restart", ui_hints={"widget": "switch", "advanced": True}),
    )
    local_audio_print_json: bool = field(
        default=False,
        metadata=_meta(help="Print raw Realtime events received by local client.",
                        hot=False, apply="restart", ui_hints={"widget": "switch", "advanced": True}),
    )
