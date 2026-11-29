"""Unit tests for pipeline_validate_service (M3 Task D).

The 3-mode validator picks: engine (instance reachable) > runtime (engine
package importable in-process) > structural (YAML parse + shape only). We
monkeypatch the mode-detection and the engine/runtime seams; structural is
exercised for real because it has no external dependency.
"""
from __future__ import annotations

import pytest

from app.core.errors import ApiError
from app.services import pipeline_validate_service as pvs
from app.services import validator_service

VALID_V2 = "schema_version: 2\nnodes:\n  vad:\n    type: vad\n    backend: mock\n"


def test_validate_engine_mode_proxies_to_engine(monkeypatch):
    monkeypatch.setattr(pvs, "_engine_reachable", lambda: True)
    sentinel = {"ok": True, "engine_version": "x", "supported_schema": [1, 2], "diagnostics": []}
    calls: dict = {}

    def fake(yaml_text, environ):
        calls["yaml_text"] = yaml_text
        calls["environ"] = environ
        return sentinel

    monkeypatch.setattr(pvs, "_validate_via_engine", fake)

    result = pvs.validate("default", VALID_V2, environ={"A": "B"})

    assert calls["yaml_text"] == VALID_V2
    assert calls["environ"] == {"A": "B"}
    assert result["mode"] == "engine"
    assert result["ok"] is True


def test_validate_runtime_mode_uses_in_process_introspection(monkeypatch):
    monkeypatch.setattr(pvs, "_engine_reachable", lambda: False)
    monkeypatch.setattr(validator_service, "mode", lambda: "runtime")
    monkeypatch.setattr(pvs, "_validate_in_process", lambda text, env: {"ok": True, "diagnostics": []})

    result = pvs.validate("default", VALID_V2)

    assert result["mode"] == "runtime"


def test_validate_structural_mode_when_engine_down_and_not_importable(monkeypatch):
    monkeypatch.setattr(pvs, "_engine_reachable", lambda: False)
    monkeypatch.setattr(validator_service, "mode", lambda: "structural")
    monkeypatch.setattr(pvs, "_validate_structural", lambda text: {"ok": True, "diagnostics": []})

    result = pvs.validate("default", VALID_V2)

    assert result["mode"] == "structural"


def test_validate_forced_mode_overrides_auto_detection(monkeypatch):
    monkeypatch.setattr(pvs, "_engine_reachable", lambda: True)  # would pick engine
    hit = {"via": None}
    monkeypatch.setattr(pvs, "_validate_structural", lambda text: hit.__setitem__("via", "structural") or {"ok": True})

    result = pvs.validate("default", VALID_V2, mode="structural")

    assert hit["via"] == "structural"
    assert result["mode"] == "structural"


def test_current_mode_engine_when_reachable(monkeypatch):
    monkeypatch.setattr(pvs, "_engine_reachable", lambda: True)
    assert pvs.current_mode() == "engine"


def test_current_mode_runtime_when_engine_down(monkeypatch):
    monkeypatch.setattr(pvs, "_engine_reachable", lambda: False)
    monkeypatch.setattr(validator_service, "mode", lambda: "runtime")
    assert pvs.current_mode() == "runtime"


def test_current_mode_structural_when_nothing_available(monkeypatch):
    monkeypatch.setattr(pvs, "_engine_reachable", lambda: False)
    monkeypatch.setattr(validator_service, "mode", lambda: "structural")
    assert pvs.current_mode() == "structural"


def test_structural_accepts_valid_v2():
    result = pvs._validate_structural(VALID_V2)

    assert result["ok"] is True
    assert result["mode"] == "structural"
    assert 2 in result["supported_schema"]
    assert result["diagnostics"] == []


def test_structural_rejects_invalid_yaml():
    result = pvs._validate_structural("schema_version: 2\n  bad: indent\n: : :")

    assert result["ok"] is False
    assert any(d["code"] == "INVALID_YAML" for d in result["diagnostics"])


def test_structural_rejects_non_mapping_top_level():
    result = pvs._validate_structural("- just\n- a\n- list\n")

    assert result["ok"] is False
    assert any(d["code"] == "NOT_A_MAPPING" for d in result["diagnostics"])


def test_structural_rejects_unsupported_schema_version():
    result = pvs._validate_structural("schema_version: 99\n")

    assert result["ok"] is False
    assert any(d["code"] == "UNSUPPORTED_SCHEMA" for d in result["diagnostics"])


def test_structural_accepts_v1_document():
    result = pvs._validate_structural("llm:\n  model: x\n")

    assert result["ok"] is True  # schema_version defaults to 1, which is supported


def test_in_process_uses_introspection_seam(monkeypatch):
    captured = {}

    def fake_introspection(text, env):
        captured["text"] = text
        captured["env"] = env
        return {"ok": True, "engine_version": "e", "supported_schema": [1], "diagnostics": []}

    monkeypatch.setattr(pvs, "_call_introspection", fake_introspection)

    result = pvs._validate_in_process(VALID_V2, {"X": "1"})

    assert captured["text"] == VALID_V2
    assert captured["env"] == {"X": "1"}
    assert result["ok"] is True


def test_call_introspection_raises_503_when_engine_unimportable(monkeypatch):
    # Force the import to fail by clearing the cached recovery and blocking sys.path.
    monkeypatch.setattr(validator_service, "_ensure_runtime_importable", lambda: None)

    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name.startswith("speech_to_speech.pipeline.spec.introspection"):
            raise ImportError("blocked for test")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    with pytest.raises(ApiError) as exc_info:
        pvs._call_introspection(VALID_V2, {})

    assert exc_info.value.status == 503
    assert exc_info.value.code == "engine_unavailable"
