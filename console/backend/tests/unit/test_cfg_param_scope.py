"""cfg_param_scope.resolve_scope 单元测试。"""
from __future__ import annotations

from types import SimpleNamespace

from app.services.cfg_param_scope import resolve_scope


def _entry(stage: str = "", scope: str = "") -> SimpleNamespace:
    return SimpleNamespace(stage=stage, scope=scope)


def test_model_stages_map_to_model():
    for stage in ("llm", "stt", "tts", "vad"):
        assert resolve_scope(_entry(stage=stage)) == "model"


def test_runtime_maps_to_pipeline():
    assert resolve_scope(_entry(stage="runtime")) == "pipeline"


def test_server_maps_to_service():
    assert resolve_scope(_entry(stage="server")) == "service"


def test_node_global_stages_map_to_global():
    for stage in ("client", "deploy", "env"):
        assert resolve_scope(_entry(stage=stage)) == "global"


def test_unknown_stage_falls_back_to_global():
    assert resolve_scope(_entry(stage="anything")) == "global"
    assert resolve_scope(_entry(stage="")) == "global"


def test_explicit_valid_scope_overrides_stage():
    # stage 会推导成 model，但显式 global 覆盖
    assert resolve_scope(_entry(stage="llm", scope="global")) == "global"
    assert resolve_scope(_entry(stage="client", scope="service")) == "service"


def test_explicit_invalid_scope_falls_back_to_stage():
    assert resolve_scope(_entry(stage="llm", scope="bogus")) == "model"
    assert resolve_scope(_entry(stage="", scope="")) == "global"
