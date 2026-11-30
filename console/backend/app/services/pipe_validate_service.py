"""3-mode pipeline document validation for the editor (spec 2026-11-28 §8).

Tier selection (best available wins):
1. **engine**   — the live pipeline instance is reachable; proxy to its
                  `/internal/validate` (the same diagnostics a running engine
                  reports, including env-resolved values).
2. **runtime**  — the engine package is importable in-process; call M2's
                  `introspection.validate_yaml` directly (offline, no network).
3. **structural** — neither; parse the YAML and check the top-level shape.
                  Never claims a document is good, only that it isn't obviously
                  broken.

All tiers return the same contract shape:
`{ok, engine_version, supported_schema, diagnostics, mode}`.
"""
from __future__ import annotations

import os
import time
from typing import Any

import httpx
import yaml

from app.core.errors import ApiError
from app.services import validator_service

SUPPORTED_SCHEMA = (1, 2)
_PROBE_TIMEOUT_S = 2.0
_VALIDATE_TIMEOUT_S = 10.0
_PROBE_TTL_S = 5.0

# Cheap reachability probe, cached briefly so a burst of editor validations
# doesn't hammer the instance with a GET each time.
_probe_cache: dict[str, Any] = {"ts": 0.0, "ok": False}


def current_mode() -> str:
    """The tier the next `validate()` call would take, with no caller override."""
    if _engine_reachable():
        return "engine"
    if validator_service.mode() == "runtime":
        return "runtime"
    return "structural"


def validate(
    profile: str,
    yaml_text: str,
    *,
    environ: dict[str, str] | None = None,
    mode: str | None = None,
) -> dict[str, Any]:
    resolved_mode = mode or current_mode()
    if resolved_mode == "engine":
        result = _validate_via_engine(yaml_text, environ)
    elif resolved_mode == "runtime":
        result = _validate_in_process(yaml_text, environ)
    else:
        result = _validate_structural(yaml_text)
    result.setdefault("mode", resolved_mode)
    return result


def _engine_reachable() -> bool:
    now = time.monotonic()
    if now - _probe_cache["ts"] < _PROBE_TTL_S:
        return bool(_probe_cache["ok"])
    ok = _probe_engine()
    _probe_cache["ts"] = now
    _probe_cache["ok"] = ok
    return ok


def _probe_engine() -> bool:
    token = os.environ.get("S2S_INTERNAL_TOKEN", "").strip()
    if not token:
        return False
    try:
        from app.config import console  # noqa: PLC0415
        base = (console.pipeline_base_url or "").rstrip("/")
    except Exception:  # noqa: BLE001 - misconfigured console ≠ a reachable engine
        return False
    if not base:
        return False
    try:
        response = httpx.get(
            f"{base}/internal/catalog",
            headers={"Authorization": f"Bearer {token}"},
            timeout=_PROBE_TIMEOUT_S,
        )
    except httpx.HTTPError:
        return False
    return response.status_code == 200


def _validate_via_engine(yaml_text: str, environ: dict[str, str] | None) -> dict[str, Any]:
    token = os.environ.get("S2S_INTERNAL_TOKEN", "").strip()
    if not token:
        raise ApiError(
            "internal_token_missing",
            "S2S_INTERNAL_TOKEN is not configured for the console",
            502,
        )
    from app.config import console  # noqa: PLC0415

    url = f"{console.pipeline_base_url.rstrip('/')}/internal/validate"
    try:
        response = httpx.post(
            url,
            json={"yaml_text": yaml_text, "environ": environ or {}},
            headers={"Authorization": f"Bearer {token}"},
            timeout=_VALIDATE_TIMEOUT_S,
        )
    except httpx.HTTPError as exc:
        raise ApiError(
            "pipeline_unavailable",
            f"the pipeline is not reachable: {type(exc).__name__}",
            502,
        ) from exc

    if response.status_code in (401, 503):
        raise ApiError(
            "pipeline_token_missing",
            "the pipeline rejected the internal token; check S2S_INTERNAL_TOKEN",
            502,
        )
    if response.status_code == 404:
        raise ApiError(
            "not_implemented",
            "this pipeline has no /internal/validate yet; publish instead",
            501,
        )

    body = _json(response)
    if response.status_code >= 400:
        error = body.get("error") if isinstance(body.get("error"), dict) else {}
        raise ApiError(
            str(error.get("code") or "validate_failed"),
            str(error.get("message") or "validation failed"),
            response.status_code,
        )
    return body


def _validate_in_process(yaml_text: str, environ: dict[str, str] | None) -> dict[str, Any]:
    result = _call_introspection(yaml_text, environ or {})
    return dict(result)


def _call_introspection(yaml_text: str, environ: dict[str, str]) -> dict[str, Any]:
    validator_service._ensure_runtime_importable()
    try:
        from speech_to_speech.pipeline.spec.introspection import validate_yaml
    except Exception as exc:  # noqa: BLE001
        raise ApiError("engine_unavailable", f"in-process validation not available: {exc}", 503) from exc
    try:
        return validate_yaml(yaml_text, environ=environ)
    except ApiError:
        raise
    except Exception as exc:  # noqa: BLE001 - a validator bug must not 500 the console
        raise ApiError("engine_unavailable", f"in-process validation failed: {exc}", 503) from exc


def _validate_structural(yaml_text: str) -> dict[str, Any]:
    diagnostics: list[dict[str, Any]] = []
    try:
        parsed = yaml.safe_load(yaml_text)
    except yaml.YAMLError as exc:
        return {
            "ok": False,
            "engine_version": None,
            "supported_schema": list(SUPPORTED_SCHEMA),
            "diagnostics": [_diag("error", "INVALID_YAML", f"YAML parse error: {exc}")],
            "mode": "structural",
        }
    if not isinstance(parsed, dict):
        return {
            "ok": False,
            "engine_version": None,
            "supported_schema": list(SUPPORTED_SCHEMA),
            "diagnostics": [_diag("error", "NOT_A_MAPPING", "the top level is not a mapping")],
            "mode": "structural",
        }

    schema_version = parsed.get("schema_version", 1)
    if schema_version not in SUPPORTED_SCHEMA:
        diagnostics.append(
            _diag(
                "error",
                "UNSUPPORTED_SCHEMA",
                f"schema_version {schema_version!r} is not in {SUPPORTED_SCHEMA}",
            )
        )

    return {
        "ok": not any(d["level"] == "error" for d in diagnostics),
        "engine_version": None,
        "supported_schema": list(SUPPORTED_SCHEMA),
        "diagnostics": diagnostics,
        "mode": "structural",
    }


def _diag(level: str, code: str, message: str, path: str | None = None) -> dict[str, Any]:
    entry: dict[str, Any] = {"level": level, "code": code, "message": message}
    if path is not None:
        entry["path"] = path
    return entry


def get_catalog() -> dict[str, Any]:
    """Node-type/backend catalog for the editor.

    Proxies the running engine's `/internal/catalog` when reachable (its view
    of installed backends is authoritative); otherwise builds the same catalog
    in-process from M2 `introspection.build_catalog`. Never 500s — an
    unavailable engine degrades to the in-process build, and only if that also
    fails does it surface `engine_unavailable`.
    """
    if _engine_reachable():
        return _proxy_get("/internal/catalog")
    return _build_catalog_in_process()


def get_graph() -> dict[str, Any]:
    """The live runtime graph from a running instance (spec §8.2).

    Graph state is inherently live, so there is no in-process fallback: no
    reachable instance means `graph_unavailable` (503).
    """
    if not _engine_reachable():
        raise ApiError("graph_unavailable", "no running pipeline instance to query", 503)
    return _proxy_get("/internal/graph")


def get_graph_for_instance(instance_id: str, session) -> dict[str, Any]:
    """Per-instance runtime graph proxy that returns structured offline (M5 §6.4).

    Unlike :func:`get_graph` (single configured engine, raises on failure), this
    resolves the instance's ``base_url`` and never raises: callers get
    ``{"offline": bool, "graph": dict|None, "reason": str|None}`` so the runtime
    panel renders an "instance offline" state instead of an error banner.
    """
    token = os.environ.get("S2S_INTERNAL_TOKEN", "").strip()
    base_url: str | None = None
    if instance_id:
        try:
            from app.repositories.bas_instance_repository import BasInstanceRepository

            row = BasInstanceRepository(session).get_by_instance_id(instance_id)
            if row and row.base_url:
                base_url = row.base_url
        except Exception:  # noqa: BLE001 — lookup failure falls back to the default engine
            base_url = None
    if not base_url:
        from app.config import console  # noqa: PLC0415

        base_url = console.pipeline_base_url or None
    if not base_url:
        return {"offline": True, "graph": None, "reason": "not_configured"}
    if not token:
        return {"offline": True, "graph": None, "reason": "token_missing"}
    url = f"{base_url.rstrip('/')}/internal/graph"
    try:
        response = httpx.get(
            url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=_VALIDATE_TIMEOUT_S,
        )
    except httpx.HTTPError:
        return {"offline": True, "graph": None, "reason": "unreachable"}
    if response.status_code >= 400:
        return {"offline": True, "graph": None, "reason": f"http_{response.status_code}"}
    return {"offline": False, "graph": _json(response), "reason": None}


def _build_catalog_in_process() -> dict[str, Any]:
    validator_service._ensure_runtime_importable()
    try:
        from speech_to_speech.pipeline.spec.introspection import build_catalog
    except Exception as exc:  # noqa: BLE001
        raise ApiError("engine_unavailable", f"catalog not available: {exc}", 503) from exc
    try:
        return build_catalog()
    except ApiError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ApiError("engine_unavailable", f"catalog build failed: {exc}", 503) from exc


def _proxy_get(path: str) -> dict[str, Any]:
    token = os.environ.get("S2S_INTERNAL_TOKEN", "").strip()
    if not token:
        raise ApiError(
            "internal_token_missing",
            "S2S_INTERNAL_TOKEN is not configured for the console",
            502,
        )
    from app.config import console  # noqa: PLC0415

    url = f"{console.pipeline_base_url.rstrip('/')}{path}"
    try:
        response = httpx.get(
            url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=_VALIDATE_TIMEOUT_S,
        )
    except httpx.HTTPError as exc:
        raise ApiError(
            "pipeline_unavailable",
            f"the pipeline is not reachable: {type(exc).__name__}",
            502,
        ) from exc

    if response.status_code in (401, 503):
        raise ApiError(
            "pipeline_token_missing",
            "the pipeline rejected the internal token; check S2S_INTERNAL_TOKEN",
            502,
        )
    if response.status_code == 404:
        raise ApiError("not_implemented", f"this pipeline has no {path} yet", 501)
    if response.status_code >= 400:
        raise ApiError("pipeline_unavailable", f"pipeline returned {response.status_code} for {path}", 502)
    return _json(response)


def _json(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}
