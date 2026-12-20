"""DuplexKit streaming-KV bridge LLM backend arguments (W4, spec A).

The backend talks to an external DuplexKit ``streaming_kv_server`` over the
``/v1/duplex/*`` HTTP+SSE API. It is strictly default-off: no bridge process
or network endpoint is contacted unless ``duplex-kv`` is explicitly selected
as the LLM backend.

Metadata convention
-------------------
Only argparse/HfArgumentParser-standard keys (currently ``help``) are placed
in ``field(metadata=...)``. Repository UI/hot-reload keys such as
``hot_reloadable`` / ``scope`` are read by the registry/config layer from
other metadata carriers; placing unknown keywords at the metadata top level
makes transformers' ``HfArgumentParser`` raise
``TypeError: _StoreAction.__init__() got an unexpected keyword argument ...``.
"""

from dataclasses import dataclass, field


@dataclass
class DuplexKVLanguageModelArguments:
    """Configuration for the DuplexKit streaming-KV HTTP bridge backend."""

    model_name: str = field(
        default="duplex-kv-default",
        metadata={"help": "Placeholder model id of the external DuplexKit bridge brain."},
    )
    bridge_url: str = field(
        default="http://127.0.0.1:8080",
        metadata={"help": "Base URL of the DuplexKit streaming_kv_server bridge."},
    )
    bridge_timeout_ms: int = field(
        default=1500,
        metadata={"help": "Timeout in milliseconds for short control calls (reset/push/cancel/profile)."},
    )
    request_timeout_s: float = field(
        default=120.0,
        metadata={"help": "Read timeout in seconds for the speak_stream SSE response."},
    )
    profile_name: str = field(
        default="gemma4-e4b",
        metadata={"help": "DuplexKit server profile name (informational; the server owns the loaded profile)."},
    )
    n_ctx: int = field(
        default=8192,
        metadata={"help": "Context size advertised for the bridge session (server-side value wins)."},
    )
    n_seq_max: int = field(
        default=4,
        metadata={"help": "Maximum KV sequences advertised for the bridge session."},
    )
    session_seq_group: bool = field(
        default=True,
        metadata={"help": "Use a dedicated KV sequence group per logical session (forward-compatible hint)."},
    )
    reset_system_prompt: bool = field(
        default=True,
        metadata={"help": "Call /v1/duplex/reset with the assembled persona prompt before each new session."},
    )
    enable_tools: bool = field(
        default=False,
        metadata={"help": "Forward session tool definitions to the bridge reset payload."},
    )
    stream: bool = field(
        default=True,
        metadata={"help": "Consume speak_stream as SSE (the only bridge response mode)."},
    )
    language: str = field(
        default="zh",
        metadata={"help": "Fallback output language code attached to emitted chunks."},
    )
