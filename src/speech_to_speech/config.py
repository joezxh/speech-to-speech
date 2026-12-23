"""Offline configuration APIs. Existing startup interfaces are unchanged."""

from __future__ import annotations

import math
import os
import re
import types
from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import MISSING, dataclass, field, fields, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, NoReturn, Union, get_args, get_origin, get_type_hints

from speech_to_speech.model_registry import get_model, load_param_types

if TYPE_CHECKING:
    from speech_to_speech.backend_registry import BackendSelection
    from speech_to_speech.model_registry import ModelCard

_ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}\Z")
# Model ids may contain dots (e.g. qwen3-tts-1.7b-customvoice); block/pipeline ids use the stricter _ID above.
_MODEL_ID = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,63}\Z")
_ENV = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_INTEGER = re.compile(r"[+-]?[0-9]+\Z")
_FLOAT = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")
_STAGES = ("vad", "stt", "llm", "tts")
_MODULE_PROCESS = {"log_level", "log_transcripts", "torch_num_threads"}
# 2026-12-22 配置统一：runtime.livekit_worker 的合法键（= prod.yaml 显式键）。
# 新增 worker 参数时需同步本集合。
_LIVEKIT_WORKER_FIELDS = {
    "enabled",
    "url",
    "api_key",
    "api_secret",
    "asr_mode",
    "health_port",
    "agent_name",
    "load_threshold",
    "voice_gateway_base_url",
    "voice_asr_model",
    "asr_base_url",
    "asr_max_attempts",
    "asr_max_segment_sec",
    "vad_min_silence_sec",
    "vad_min_speech_sec",
    "vad_prefix_padding_sec",
    "max_speech_sec",
    "diarization_base_url",
    "diarization_timeout_sec",
    "diarization_min_sub_sec",
    "diarization_max_subsegments",
    "ser_gateway_base_url",
    "ser_health_path",
}
_MODULE_SELECTORS = {"stt", "llm_backend", "tts"}
_MODULE_PIPELINE = {
    "stt_supported_languages",
    "tts_supported_languages",
    "stt_auto_language_supported",
    "tts_auto_language_supported",
    "diarization",
    "diarization_model_name",
    "diarization_revision",
    "diarization_device",
    "diarization_dtype",
    "diarization_streaming_mode",
    "diarization_threshold",
    "detect_llm_output_language",
    "device",
    "mac_optimal_settings",
    "enable_live_transcription",
    "live_transcription_update_interval",
    "enable_llm_proxy",
    "llm_proxy_connect_timeout_s",
    "enable_visemes",
    "stv_model_name",
    "stv_device",
}
_PATH_FIELDS = {
    "vad_firered_model_dir",
    "smart_turn_model_path",
    "irodori_ref_audio",
    "omnivoice_ref_audio",
    "omnivoice_voice_clone_prompt",
    "omnivoice_ref_voices_dir",
    "qwen3_tts_gguf_talker_path",
    "qwen3_tts_gguf_codec_path",
    "qwen3_tts_ref_cache_dir",
    "qwen3_tts_ref_audio",
    "qwen3_tts_ref_spk",
    "qwen3_tts_ref_rvq",
    "voxcpm_tts_ref_audio",
    "firered_tts3_ref_audio",
}

# 通用名共享字段（stt_model_name / tts_model_name）只在路径语义的后端展开为
# 相对 YAML 目录的本地路径；HF repo id 形态（parakeet nvidia/... 等）不展开。
_PATH_FIELDS_BY_CONFIG_TYPE = {
    "FireRedASR2AEDSTTHandlerArguments": {"stt_model_name"},
    "FireRedTTS3HandlerArguments": {"tts_model_name"},
}


class ConfigurationError(ValueError):
    """A sanitized configuration diagnostic that does not echo input values."""


@dataclass
class ConfigDocument:
    """Unresolved file data and source locations. Data can contain secrets."""

    path: Path
    data: dict[str, Any] = field(repr=False)
    locations: dict[tuple[str | int, ...], tuple[int, int]] = field(default_factory=dict, repr=False)


@dataclass
class ResolvedStage:
    block_id: str = field(repr=False)
    kind: str
    backend: str
    settings: dict[str, Any] = field(repr=False)
    selection: BackendSelection | None = field(default=None, repr=False)


@dataclass
class ResolvedPipeline:
    num_pipelines: int
    stages: dict[str, ResolvedStage] = field(repr=False)
    options: dict[str, Any] = field(repr=False)
    model_cards: Mapping[str, ModelCard] = field(default_factory=dict, repr=False)
    # Streaming KV probe / LCP settings (StreamingKVProbeArguments field set),
    # resolved from the same pipeline options mapping; empty when unconfigured.
    kv_probe: dict[str, Any] = field(default_factory=dict, repr=False)


@dataclass
class ResolvedConfig:
    runtime: dict[str, Any] = field(repr=False)
    pipelines: dict[str, ResolvedPipeline] = field(repr=False)
    client: dict[str, Any] | None = field(default=None, repr=False)
    sources: dict[tuple[str | int, ...], str] = field(default_factory=dict, repr=False)
    # Raw source document (the parsed YAML mapping). Retained so M2 /internal/graph
    # can reconstruct the declared graph without re-reading the file; additive field
    # with a default so existing positional construction is unaffected.
    data: dict[str, Any] = field(default_factory=dict, repr=False)


def _error(document: ConfigDocument, path: tuple[str | int, ...], message: str) -> NoReturn:
    mark = document.locations.get(path)
    location = str(document.path)
    if mark:
        location += f":{mark[0]}:{mark[1]}"
    # Only schema field names and validated identifiers can appear in diagnostics.
    safe_path = ".".join(str(part) for part in path if isinstance(part, int) or _ID.fullmatch(part))
    raise ConfigurationError(f"{location}: {safe_path or 'document'}: {message}") from None


def _expand_home(path: Path) -> Path:
    """Expand the home directory, rejecting ``~name`` on Windows.

    Windows maps ``~name`` to a sibling of the current user's home instead of failing,
    so it could read another user's folder. Unix keeps its normal ``~name`` behavior.
    """
    first = path.parts[0] if path.parts else ""
    if os.name == "nt" and first.startswith("~") and first != "~":
        raise RuntimeError("Unsupported home directory form")
    return path.expanduser()


def load_config(path: str | Path) -> ConfigDocument:
    """Load one bounded YAML file without importing runtime or registry modules."""
    path = Path(path)
    expansion_failure = False
    try:
        path = _expand_home(path).absolute()
    except RuntimeError:
        expansion_failure = True
    if expansion_failure:
        raise ConfigurationError("Configuration file: Cannot expand the home directory; provide an absolute path.")
    if path.suffix.lower() not in {".yaml", ".yml"}:
        guidance = (
            "Use the existing flat JSON interface for legacy JSON input."
            if path.suffix.lower() == ".json"
            else "Use a .yaml or .yml file."
        )
        raise ConfigurationError(f"{path}: {guidance}")
    from speech_to_speech._config_yaml import read_document

    return read_document(path)


def _metadata() -> tuple[Any, Any, Any, dict[str, Any]]:
    from speech_to_speech.arguments_classes.module_arguments import ModuleArguments
    from speech_to_speech.arguments_classes.realtime_server_arguments import RealtimeServerArguments
    from speech_to_speech.arguments_classes.vad_arguments import VADHandlerArguments
    from speech_to_speech.backend_registry import LLM_BACKENDS, STT_BACKENDS, TTS_BACKENDS

    return (
        ModuleArguments,
        RealtimeServerArguments,
        VADHandlerArguments,
        {"stt": STT_BACKENDS, "llm": LLM_BACKENDS, "tts": TTS_BACKENDS},
    )


def _client_type() -> Any:
    from speech_to_speech.api.openai_realtime.audio_client import RealtimeAudioClientConfig

    return RealtimeAudioClientConfig


def _mapping(
    document: ConfigDocument, value: Any, path: tuple[str | int, ...], allowed: set[str] | None = None
) -> dict[str, Any]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        _error(document, path, "Use a mapping with string keys.")
    if allowed is not None and set(value) - allowed:
        _error(document, path, "Unknown field; use only documented fields.")
    return value


def _is_env(value: Any) -> bool:
    return isinstance(value, dict) and "env" in value


def _json_value(document: ConfigDocument, value: Any, path: tuple[str | int, ...]) -> None:
    if value is None or type(value) in (str, bool, int):
        return
    if type(value) is float and math.isfinite(value):
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _json_value(document, item, (*path, index))
        return
    if isinstance(value, dict) and all(isinstance(key, str) for key in value):
        for key, item in value.items():
            _json_value(document, item, path)
        return
    _error(document, path, "Use finite JSON-compatible values.")


def _value(
    document: ConfigDocument, value: Any, expected: Any, path: tuple[str | int, ...], environ: Mapping[str, str] | None
) -> Any:
    origin, args = get_origin(expected), get_args(expected)
    # Open provider dictionaries are literal JSON, including dictionaries with an 'env' key.
    if expected is Any or origin is dict or expected is dict:
        _json_value(document, value, path)
        if origin is dict or expected is dict:
            if not isinstance(value, dict):
                _error(document, path, "Use a YAML mapping.")
        return deepcopy(value)
    if _is_env(value):
        if set(value) != {"env"} or not isinstance(value["env"], str) or not _ENV.fullmatch(value["env"]):
            _error(document, path, "Use {env: NAME} with a valid environment name.")
        targets = args if origin in (Union, types.UnionType) else (expected,)
        if not any(target in (str, bool, int, float) or get_origin(target) is Literal for target in targets):
            _error(document, path, "Environment references require scalar fields; collections must use YAML.")
        if environ is None:
            return deepcopy(value)
        if value["env"] not in environ:
            _error(document, path, "Required environment reference is missing; supply it explicitly.")
        text = environ[value["env"]]
        if not isinstance(text, str):
            _error(document, path, "Environment values must be strings.")
        targets = args if origin in (Union, types.UnionType) else (expected,)
        if origin is Literal:
            targets = tuple(type(item) for item in args)
        if str in targets:
            value = text
        elif bool in targets and text in ("true", "false"):
            value = text == "true"
        elif int in targets and _INTEGER.fullmatch(text):
            number_failure = False
            try:
                value = int(text)
            except ValueError:
                number_failure = True
            if number_failure:
                _error(document, path, "Integer is too large; use a bounded decimal value.")
        elif float in targets and _FLOAT.fullmatch(text):
            value = float(text)
        else:
            _error(document, path, "Environment value has an invalid scalar type; collections must use YAML.")
    if origin in (Union, types.UnionType):
        # Select by literal type first, so invalid values do not leak through exception chains.
        for target in args:
            if target is type(None) and value is None:
                return None
            base = get_origin(target) or target
            if (
                base is Any
                or (base is float and type(value) in (int, float))
                or (isinstance(base, type) and type(value) is base)
            ):
                return _value(document, value, target, path, environ)
        _error(document, path, "Value does not match the nullable field type.")
    if origin is Literal:
        if not any(type(value) is type(item) and value == item for item in args):
            _error(document, path, "Choose a supported literal value.")
        return value
    if origin in (list, tuple) or expected in (list, tuple):
        if not isinstance(value, list):
            _error(document, path, "Use a YAML sequence.")
        element_type = args[0] if args else Any
        return [_value(document, item, element_type, (*path, index), environ) for index, item in enumerate(value)]
    if expected is float:
        if type(value) not in (int, float):
            _error(document, path, "Use a finite number.")
        overflow = False
        try:
            value = float(value)
        except OverflowError:
            overflow = True
        if overflow or not math.isfinite(value):
            _error(document, path, "Use a finite number.")
        return value
    if type(value) is not expected:
        _error(document, path, "Value does not match the field type; quoted scalars remain strings.")
    return deepcopy(value)


def _settings(
    document: ConfigDocument,
    supplied: Any,
    config_type: Any,
    path: tuple[str | int, ...],
    environ: Mapping[str, str] | None,
    sources: dict[Any, str] | None = None,
    only: set[str] | None = None,
    exclude: set[str] | None = None,
) -> dict[str, Any]:
    definitions = {
        item.name: item
        for item in fields(config_type)
        if (only is None or item.name in only) and item.name not in (exclude or set())
    }
    supplied = _mapping(document, supplied, path, set(definitions))
    hints = get_type_hints(config_type)
    result: dict[str, Any] = {}
    for name, definition in definitions.items():
        location = (*path, name)
        explicit = name in supplied
        if not explicit:
            if definition.default is not MISSING:
                value = deepcopy(definition.default)
            elif definition.default_factory is not MISSING:
                value = definition.default_factory()
            else:
                _error(document, location, "Provide the required field.")
        else:
            value = supplied[name]
            if config_type.__name__ == "VADHandlerArguments" and name == "max_speech_ms" and value is None:
                value = float("inf")
            else:
                value = _value(document, value, hints[name], location, environ)
            if not _is_env(value) and "choices" in definition.metadata and value not in definition.metadata["choices"]:
                _error(document, location, "Choose one of the existing supported field choices.")
        if sources is not None:
            reference = (
                explicit
                and _is_env(supplied[name])
                and hints[name] not in (Any, dict)
                and get_origin(hints[name]) is not dict
            )
            sources[location] = "environment" if reference else "file" if explicit else "default"
        path_fields = _PATH_FIELDS | _PATH_FIELDS_BY_CONFIG_TYPE.get(config_type.__name__, set())
        if environ is not None and explicit and name in path_fields and value:
            expansion_failure = False
            try:
                candidate = _expand_home(Path(value))
            except RuntimeError:
                expansion_failure = True
            if expansion_failure:
                _error(document, location, "Cannot expand the home directory; provide an absolute path.")
            value = str(candidate if candidate.is_absolute() else document.path.parent / candidate)
        result[name] = value
    return result


def _split_pipeline_kv_options(raw_options: Any) -> tuple[Any, dict[str, Any]]:
    """Split raw pipeline ``options`` into core and streaming-KV mappings.

    ``StreamingKVProbeArguments`` owns the 14 ``kv_*``/``enable_streaming_kv_probe``
    keys, while :class:`ModuleArguments` owns the historical pipeline keys.
    Returning the raw non-mapping untouched lets :func:`_settings` emit the
    standard "Use a mapping with string keys" diagnostic.
    """
    if not isinstance(raw_options, dict):
        return raw_options, {}
    from speech_to_speech.arguments_classes.streaming_kv_probe_arguments import KV_PROBE_FIELD_NAMES

    kv_supplied = {key: value for key, value in raw_options.items() if key in KV_PROBE_FIELD_NAMES}
    core_supplied = {key: value for key, value in raw_options.items() if key not in KV_PROBE_FIELD_NAMES}
    return core_supplied, kv_supplied


def _client_settings(
    document: ConfigDocument,
    supplied: Any,
    environ: Mapping[str, str] | None,
    sources: dict[tuple[str | int, ...], str] | None = None,
) -> dict[str, Any]:
    path = ("runtime", "client")
    supplied = _mapping(document, supplied, path)
    result = _settings(
        document,
        {key: value for key, value in supplied.items() if key != "tool_module"},
        _client_type(),
        path,
        environ,
        sources,
        exclude={"tool_executor"},
    )
    buffer = result["playback_buffer_ms"]
    if not _is_env(buffer) and buffer < 0:
        _error(document, (*path, "playback_buffer_ms"), "Use a finite non-negative playback buffer.")
    threshold = result["vad_threshold"]
    if threshold is not None and not _is_env(threshold) and not 0 <= threshold <= 1:
        _error(document, (*path, "vad_threshold"), "Use a VAD threshold from 0 to 1.")
    tool_module = supplied.get("tool_module")
    result["tool_module"] = _value(document, tool_module, str | None, (*path, "tool_module"), environ)
    if sources is not None:
        sources[(*path, "tool_module")] = (
            "environment" if _is_env(tool_module) else "file" if "tool_module" in supplied else "default"
        )
    return result


def _check_composition(
    document: ConfigDocument,
    name: str,
    stage_blocks: dict[str, Any],
    options: dict[str, Any],
    registries: dict[str, Any],
) -> None:
    path = ("pipelines", name, "options")
    capabilities = registries["llm"][stage_blocks["llm"]["backend"]].capabilities
    bypass = stage_blocks["stt"]["backend"] == "none"
    if bypass and not capabilities.supports_audio_input:
        _error(document, ("pipelines", name, "stages", "llm"), "STT bypass requires an audio-input LLM backend.")
    model = options.get("diarization_model_name")
    diarization = options.get("diarization")
    active = (not _is_env(model) and bool(model)) or diarization is True
    if active:
        if bypass:
            _error(document, path, "Speaker-aware conversation requires an STT backend.")
        threshold = options["diarization_threshold"]
        if not _is_env(threshold) and not 0 < threshold < 1:
            _error(document, path, "Diarization threshold must be between zero and one.")
    proxy = options.get("enable_llm_proxy")
    if not _is_env(proxy) and proxy and not capabilities.supports_llm_proxy:
        _error(document, path, "The selected LLM backend does not support the proxy.")


def _validate_models_section(document: ConfigDocument) -> None:
    """Validate the optional top-level models: mapping without reading env values."""
    if "models" not in document.data:
        return
    models = _mapping(document, document.data["models"], ("models",))
    for model_id, overrides in models.items():
        path = ("models", model_id)
        if not _MODEL_ID.fullmatch(model_id):
            _error(document, path, "Use valid model identifiers.")
        overrides = _mapping(document, overrides, path, {"repo_id", "default_load_params"})
        try:
            card = get_model(model_id)
        except ValueError as exc:
            _error(document, path, f"Choose a registered model id. {exc}")
        if card.status == "deprecated" and "repo_id" in overrides:
            # Deprecated cards stay queryable, but never point a deployment at their weights.
            _error(document, path, "Deprecated non-commercial weights cannot be configured; use spec section 6.4.")
        params = _mapping(document, overrides.get("default_load_params", {}), (*path, "default_load_params"))
        allowed = load_param_types(model_id)
        unknown = sorted(set(params) - set(allowed))
        if unknown:
            _error(document, (*path, "default_load_params"), "Unknown load param; use config_type fields.")
        for key, value in params.items():
            _value(document, value, allowed[key], (*path, "default_load_params", key), None)
        if "repo_id" in overrides:
            _value(document, overrides["repo_id"], str, (*path, "repo_id"), None)


def _apply_model_overrides(document: ConfigDocument, environment: Mapping[str, str]) -> dict[str, ModelCard]:
    """Return per-pipeline card copies; never mutate the global registry."""
    if "models" not in document.data:
        return {}
    resolved: dict[str, ModelCard] = {}
    for model_id, overrides in document.data["models"].items():
        path = ("models", model_id)
        card = get_model(model_id)
        updates: dict[str, Any] = {}
        if "repo_id" in overrides:
            updates["repo_id"] = _value(document, overrides["repo_id"], str, (*path, "repo_id"), environment)
        if "default_load_params" in overrides:
            allowed = load_param_types(model_id)
            updates["default_load_params"] = {
                key: _value(document, value, allowed[key], (*path, "default_load_params", key), environment)
                for key, value in overrides["default_load_params"].items()
            }
        resolved[model_id] = replace(card, **updates)
    return resolved


def validate_config(document: ConfigDocument) -> None:
    """Validate every definition without reading environment values or starting resources."""
    module, server, vad, registries = _metadata()
    data = _mapping(
        document,
        document.data,
        (),
        # 2026-12-22 配置统一：integrations/evals/deployment 由 unified_settings
        # 拥有并做类型/choices 校验，这里只做"必须是 mapping"的结构校验。
        {"schema_version", "runtime", "blocks", "pipelines", "models", "nodes", "integrations", "evals", "deployment"},
    )
    schema_version = data.get("schema_version")
    if type(schema_version) is not int or schema_version not in (1, 2):
        _error(document, ("schema_version",), "Use integer schema_version: 1 or 2.")
    runtime = _mapping(
        document,
        data.get("runtime", {}),
        ("runtime",),
        _MODULE_PROCESS
        | {
            "server",
            "client",
            "livekit_worker",
            "process_env",
            "agent",
            "instance",
        },
    )
    # 统一配置新增 runtime 子段：仅约束为 mapping，字段级校验在 unified_settings。
    for _runtime_section in ("process_env", "agent", "instance"):
        if _runtime_section in runtime:
            _mapping(document, runtime[_runtime_section], ("runtime", _runtime_section))
    for _top_section in ("integrations", "evals", "deployment"):
        if _top_section in data:
            _mapping(document, data[_top_section], (_top_section,))
    _settings(
        document,
        {key: value for key, value in runtime.items() if key in _MODULE_PROCESS},
        module,
        ("runtime",),
        None,
        only=_MODULE_PROCESS,
    )
    _settings(document, runtime.get("server", {}), server, ("runtime", "server"), None)
    if "livekit_worker" in runtime:
        # 2026-12-22 配置统一：本段承载 livekit_worker/worker.py 的全部调参
        # （url/api_key/asr_mode/vad_*/asr_*/diarization_* 等）。保留未知键拒绝，
        # 合法集合 = prod.yaml 显式键；字段类型与取值由 worker 读取侧校验，
        # 这里只约束键集合并校验 enabled。
        worker = _mapping(
            document, runtime["livekit_worker"], ("runtime", "livekit_worker"), _LIVEKIT_WORKER_FIELDS
        )
        _value(document, worker.get("enabled", False), bool, ("runtime", "livekit_worker", "enabled"), None)
    if "client" in runtime:
        _client_settings(document, runtime["client"], None)
    blocks = _mapping(document, data.get("blocks"), ("blocks",))
    pipelines = _mapping(document, data.get("pipelines"), ("pipelines",))
    if not blocks or not pipelines:
        _error(document, (), "Define nonempty blocks and pipelines mappings.")
    for name, block in blocks.items():
        path = ("blocks", name)
        if not _ID.fullmatch(name):
            _error(
                document,
                ("blocks",),
                "Use IDs of 1 to 64 letters, digits, underscores or hyphens, starting with a letter.",
            )
        block = _mapping(document, block, path, {"kind", "backend", "settings"})
        kind, backend = block.get("kind"), block.get("backend")
        if not isinstance(kind, str) or kind not in _STAGES or not isinstance(backend, str):
            _error(document, path, "Provide a supported kind and literal backend name.")
        if kind == "vad":
            if backend not in next(item for item in fields(vad) if item.name == "vad").metadata["choices"]:
                _error(document, path, "Choose a supported VAD backend.")
            config_type, excluded = vad, {"vad"}
        else:
            if backend not in registries[kind]:
                _error(document, path, "Choose an existing registered backend.")
            config_type, excluded = registries[kind][backend].config_type, set()
        _settings(document, block.get("settings", {}), config_type, (*path, "settings"), None, exclude=excluded)
    for name, pipeline in pipelines.items():
        path = ("pipelines", name)
        if not _ID.fullmatch(name):
            _error(document, ("pipelines",), "Use valid case-sensitive pipeline identifiers.")
        pipeline = _mapping(document, pipeline, path, {"stages", "num_pipelines", "options"})
        stages = _mapping(document, pipeline.get("stages"), (*path, "stages"), set(_STAGES))
        if set(stages) != set(_STAGES):
            _error(document, (*path, "stages"), "Provide exactly vad, stt, llm and tts references.")
        stage_blocks = {}
        for kind, block_id in stages.items():
            if not isinstance(block_id, str) or block_id not in blocks or blocks[block_id]["kind"] != kind:
                _error(document, (*path, "stages", kind), "Reference an existing block of the matching kind.")
            stage_blocks[kind] = blocks[block_id]
        count = _value(document, pipeline.get("num_pipelines", 1), int, (*path, "num_pipelines"), None)
        if not _is_env(count) and count < 1:
            _error(document, (*path, "num_pipelines"), "Use a positive integer instance count.")
        core_options_raw, kv_options_raw = _split_pipeline_kv_options(pipeline.get("options", {}))
        options = _settings(
            document,
            core_options_raw,
            module,
            (*path, "options"),
            None,
            only=_MODULE_PIPELINE,
        )
        # Validate the streaming-KV option subset against its own dataclass;
        # resolved values are produced in resolve_config (validation-only here).
        from speech_to_speech.arguments_classes.streaming_kv_probe_arguments import StreamingKVProbeArguments

        _settings(
            document,
            kv_options_raw,
            StreamingKVProbeArguments,
            (*path, "options"),
            None,
        )
        _check_composition(document, name, stage_blocks, options, registries)
    _validate_models_section(document)
    if schema_version == 2:
        # v2 node-contract validation (§3.4): collect_diagnostics is pure; raise the
        # first error so validate_config keeps its ConfigurationError signature. v1
        # documents never reach this branch.
        from speech_to_speech.pipeline.spec.diagnostics import collect_diagnostics

        for diag in collect_diagnostics(document.data, registries=registries):
            if diag.level == "error":
                _error(document, diag.path, diag.message)


def resolve_config(
    document: ConfigDocument,
    *,
    names: Sequence[str] | None = None,
    environ: Mapping[str, str] | None = None,
    include_client: bool = False,
    client_only: bool = False,
) -> ResolvedConfig:
    """Resolve selected definitions to independent settings and existing backend selections."""
    validate_config(document)
    module, server, vad, registries = _metadata()
    definitions = document.data["pipelines"]
    if client_only:
        if names is not None:
            _error(document, ("pipelines",), "Client-only resolution does not accept pipeline names.")
        selected = []
    elif names is None:
        selected = list(definitions)
    else:
        if isinstance(names, (str, bytes)) or not isinstance(names, Sequence) or not names:
            _error(document, ("pipelines",), "Provide a nonempty sequence of pipeline names.")
        selected = list(names)
        if any(not isinstance(name, str) or name not in definitions for name in selected) or len(set(selected)) != len(
            selected
        ):
            _error(document, ("pipelines",), "Select existing names exactly once.")
    environment = dict(os.environ if environ is None else environ)
    sources: dict[tuple[str | int, ...], str] = {}
    raw_runtime = document.data.get("runtime", {})
    runtime = _settings(
        document,
        {key: value for key, value in raw_runtime.items() if key in _MODULE_PROCESS},
        module,
        ("runtime",),
        environment,
        sources,
        only=_MODULE_PROCESS,
    )
    if not client_only:
        runtime["server"] = _settings(
            document, raw_runtime.get("server", {}), server, ("runtime", "server"), environment, sources
        )
        worker_block = raw_runtime.get("livekit_worker", {})
        enabled = False
        if isinstance(worker_block, dict) and "enabled" in worker_block:
            enabled = _value(
                document, worker_block["enabled"], bool, ("runtime", "livekit_worker", "enabled"), environment
            )
        runtime["livekit_worker"] = {"enabled": bool(enabled)}
    client = None
    if include_client or client_only:
        client = _client_settings(document, raw_runtime.get("client", {}), environment, sources)
    resolved = {}
    from speech_to_speech.backend_registry import BackendSelection

    for name in selected:
        pipeline = definitions[name]
        count = _value(
            document, pipeline.get("num_pipelines", 1), int, ("pipelines", name, "num_pipelines"), environment
        )
        if count < 1:
            _error(document, ("pipelines", name, "num_pipelines"), "Use a positive integer instance count.")
        sources[("pipelines", name, "num_pipelines")] = (
            "environment"
            if _is_env(pipeline.get("num_pipelines"))
            else "file"
            if "num_pipelines" in pipeline
            else "default"
        )
        core_options_raw, kv_options_raw = _split_pipeline_kv_options(pipeline.get("options", {}))
        options = _settings(
            document,
            core_options_raw,
            module,
            ("pipelines", name, "options"),
            environment,
            sources,
            only=_MODULE_PIPELINE,
        )
        from speech_to_speech.arguments_classes.streaming_kv_probe_arguments import StreamingKVProbeArguments

        kv_options = _settings(
            document,
            kv_options_raw,
            StreamingKVProbeArguments,
            ("pipelines", name, "options"),
            environment,
            sources,
        )
        stage_blocks = {kind: document.data["blocks"][block_id] for kind, block_id in pipeline["stages"].items()}
        _check_composition(document, name, stage_blocks, options, registries)
        stages = {}
        for kind, block_id in pipeline["stages"].items():
            block = stage_blocks[kind]
            if kind == "vad":
                config_type = vad
            else:
                spec = registries[kind][block["backend"]]
                config_type = spec.config_type
            settings = _settings(
                document,
                block.get("settings", {}),
                config_type,
                ("blocks", block_id, "settings"),
                environment,
                sources,
                exclude={"vad"} if kind == "vad" else None,
            )
            if kind == "vad":
                settings["vad"] = block["backend"]
                selection = None
            else:
                selection = BackendSelection(spec, spec.normalize(config_type(**deepcopy(settings))))
            stages[kind] = ResolvedStage(block_id, kind, block["backend"], settings, selection)
        resolved[name] = ResolvedPipeline(
            count,
            stages,
            options,
            _apply_model_overrides(document, environment),
            kv_probe=kv_options,
        )
    return ResolvedConfig(runtime, resolved, client, sources, data=document.data)
