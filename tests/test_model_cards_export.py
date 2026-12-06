"""pipeline 模型卡片/参数 schema 导出与 console 种子脚本（TDD RED → GREEN）。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from speech_to_speech.models.builtin import builtin_model_cards
from speech_to_speech.pipeline.spec.model_cards import build_model_cards


def _install_scipy_stub(monkeypatch):
    """宿主没装 scipy 时只补内部端点导入所需的两个符号。"""
    try:
        import scipy.signal  # noqa: F401

        return
    except ImportError:
        pass
    scipy = ModuleType("scipy")
    signal = ModuleType("scipy.signal")
    signal.firwin = lambda *args, **kwargs: [1.0]  # noqa: ARG005
    signal.upfirdn = lambda x, h, **kwargs: x  # noqa: ARG005
    scipy.signal = signal
    monkeypatch.setitem(sys.modules, "scipy", scipy)
    monkeypatch.setitem(sys.modules, "scipy.signal", signal)


def test_all_builtin_cards_are_exported_once():
    expected = {card.id for card in builtin_model_cards()}
    exported = build_model_cards()["cards"]
    ids = [card["id"] for card in exported]

    assert expected <= set(ids)
    assert len(ids) == len(set(ids))
    assert len(expected) >= 17


def test_export_includes_local_weight_file_names():
    cards = {card["id"]: card for card in build_model_cards()["cards"]}
    assert "qwen3-asr-0.6b-hf" in cards["qwen3-asr-1.7b-hf"]["modelFileNames"]
    assert "qwen3.5-2b" in cards["qwen3.5-4b-transformers"]["modelFileNames"]


def test_qwen3_tts_backend_exposes_literal_choices():
    backends = build_model_cards()["backends"]
    qwen3 = next(b for b in backends if b["kind"] == "tts" and b["name"] == "qwen3")

    assert qwen3["paramSchema"]["qwen3_tts.qwen3_tts_backend"]["choices"] == ["ggml", "torch"]


def test_schema_keys_use_config_prefix_and_never_export_aliases():
    backends = build_model_cards()["backends"]

    assert backends
    for backend in backends:
        for key, entry in backend["paramSchema"].items():
            assert "." in key
            assert key.startswith(f"{backend['configPrefix']}.")
            assert set(entry) <= {"type", "default", "help", "choices"}


def test_every_default_load_param_is_declared_by_its_backend():
    export = build_model_cards()
    schemas = {
        (b["kind"], b["name"]): b["paramSchema"] for b in export["backends"]
    }
    for card in export["cards"]:
        if not card["defaultLoadParams"]:
            continue
        schema = schemas[(card["kind"], card["backendName"])]
        for raw_key in card["defaultLoadParams"]:
            assert any(key.endswith(f".{raw_key}") for key in schema)


def test_model_cards_endpoint_is_fail_closed(monkeypatch):
    _install_scipy_stub(monkeypatch)
    from fastapi.testclient import TestClient

    from speech_to_speech.api.openai_realtime.websocket_router import create_app

    client = TestClient(create_app([], __import__("threading").Event()))
    monkeypatch.delenv("S2S_INTERNAL_TOKEN", raising=False)
    assert client.get("/internal/model-cards").status_code == 503

    monkeypatch.setenv("S2S_INTERNAL_TOKEN", "tok")
    response = client.get(
        "/internal/model-cards", headers={"Authorization": "Bearer tok"}
    )
    assert response.status_code == 200
    assert response.json()["pipelineVersion"]


def test_export_script_files_match_build_model_cards(tmp_path):
    repo_root = Path(__file__).resolve().parents[1]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(repo_root / "src")
    result = subprocess.run(
        [
            sys.executable,
            str(repo_root / "scripts" / "export_console_seeds.py"),
            "--out-dir",
            str(tmp_path),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    cards_seed = json.loads((tmp_path / "model_cards.json").read_text(encoding="utf-8"))
    schemas_seed = json.loads((tmp_path / "param_schemas.json").read_text(encoding="utf-8"))
    fresh = build_model_cards()

    assert cards_seed["cards"] == fresh["cards"]
    assert cards_seed["pipelineVersion"] == fresh["pipelineVersion"]
    assert schemas_seed == {
        b["backendKey"]: b["paramSchema"] for b in fresh["backends"]
    }
