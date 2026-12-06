"""Export model cards and parameter schemas for console registration.

Read-only introspection: it reflects dataclasses and registry metadata only,
never loads a handler or a weight file. The console consumes a snapshot; the
pipeline registry stays the single source of truth.
"""

from __future__ import annotations

import math
from dataclasses import MISSING, asdict, fields
from datetime import UTC, datetime
from types import UnionType
from typing import Any, Literal, Union, get_args, get_origin, get_type_hints

from speech_to_speech import __version__ as PIPELINE_VERSION
from speech_to_speech import model_registry
from speech_to_speech.backend_registry import (
    LLM_BACKENDS,
    STT_BACKENDS,
    TTS_BACKENDS,
    VAD_BACKENDS,
)

REGISTRIES: dict[str, Any] = {
    "stt": STT_BACKENDS,
    "llm": LLM_BACKENDS,
    "tts": TTS_BACKENDS,
    "vad": VAD_BACKENDS,
}


def _jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return str(value)


def _unwrap(hint: Any) -> Any:
    origin = get_origin(hint)
    if origin in (Union, UnionType):
        args = [arg for arg in get_args(hint) if arg is not type(None)]
        if len(args) == 1:
            return _unwrap(args[0])
    return hint


def _schema_type(hint: Any) -> str:
    hint = _unwrap(hint)
    if get_origin(hint) is Literal:
        args = get_args(hint)
        return _schema_type(type(args[0])) if args else "string"
    if hint in (list, tuple):
        return "array"
    if hint is dict:
        return "object"
    if hint is bool:
        return "boolean"
    if hint is int:
        return "integer"
    if hint is float:
        return "number"
    if hint is str:
        return "string"
    return "any"


def _choices(hint: Any) -> list[Any] | None:
    hint = _unwrap(hint)
    if get_origin(hint) is Literal:
        return [_jsonable(arg) for arg in get_args(hint)]
    return None


def param_schema_for(config_type: type, *, prefix: str = "") -> dict[str, dict]:
    """Reflect one backend dataclass into a JSON-schema-like field map."""
    hints = get_type_hints(config_type)
    result: dict[str, dict] = {}
    for item in fields(config_type):
        hint = hints.get(item.name, item.type)
        if item.default is not MISSING:
            default = item.default
        elif item.default_factory is not MISSING:  # type: ignore[misc]
            default = item.default_factory()  # type: ignore[misc]
        else:
            default = None
        entry: dict[str, Any] = {
            "type": _schema_type(hint),
            "default": _jsonable(default),
        }
        help_text = item.metadata.get("help")
        if help_text:
            entry["help"] = str(help_text)
        choices = _choices(hint)
        if choices is not None:
            entry["choices"] = choices
        result[f"{prefix}.{item.name}" if prefix else item.name] = entry
    return result


def _card_dict(card: Any) -> dict[str, Any]:
    return {
        "id": card.id,
        "name": card.name,
        "kind": card.kind,
        "version": card.version,
        "provider": card.provider,
        "repoId": card.repo_id,
        "weightFormat": card.weight_format,
        "backendName": card.backend_name,
        "defaultLoadParams": _jsonable(dict(card.default_load_params)),
        "minVramGb": card.min_vram_gb,
        "license": card.license,
        "status": card.status,
        "notes": card.notes,
        "modelNames": card.model_names,
        "modelFileNames": card.model_file_names,
        "deployment": card.deployment,
    }


def build_model_cards() -> dict[str, Any]:
    """Snapshot all registered cards, backends and backend parameter schemas."""
    backends: list[dict[str, Any]] = []
    for kind, registry in REGISTRIES.items():
        for name, spec in registry.items():
            prefix = spec.config_prefix or name
            backends.append(
                {
                    "backendKey": f"{kind}.{name}",
                    "name": name,
                    "kind": kind,
                    "configPrefix": prefix,
                    "vramMb": spec.vram_mb,
                    "capabilities": asdict(spec.capabilities),
                    "requiredExtra": spec.required_extra,
                    "paramSchema": param_schema_for(spec.config_type, prefix=prefix),
                }
            )
    return {
        "generatedAt": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "pipelineVersion": PIPELINE_VERSION,
        "cards": [_card_dict(card) for card in model_registry.list_models()],
        "backends": backends,
    }
