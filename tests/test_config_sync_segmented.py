"""config_sync 分段并行执行测试（hot 与 restart 桶互不跳过）。

mock 全部 I/O（落盘 / HTTP / supervisor），只验证分流、执行顺序与回执。
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from speech_to_speech.agent import config_sync
from speech_to_speech.agent.config_sync import (
    push_live_params,
    split_hot_values,
    sync_config,
)

YAML_TEXT = """\
blocks:
  vad:
    settings:
      thresh: 0.7
integrations:
  voiceprint:
    device: cuda
"""


@pytest.fixture
def settings(tmp_path):
    return SimpleNamespace(
        target_yaml=str(tmp_path / "prod.yaml"),
        target_env=str(tmp_path / "prod.env"),
        machine_id="machine-1",
        declaration_file=str(tmp_path / "nonexistent-agent.yaml"),
        supervisor_program="pipeline",
        supervisor_socket="/nonexistent/supervisor.sock",
    )


@pytest.fixture
def pipeline_io(monkeypatch):
    """mock 全部 pipeline 侧 I/O：记录调用，返回成功回执。"""
    calls = {"hot_update": [], "handler_patches": [], "restart": []}
    monkeypatch.setattr(config_sync, "get_settings", lambda: SimpleNamespace(
        get_str=lambda key, default="": "",
    ))
    monkeypatch.setattr(config_sync, "pipeline_port", lambda cfg: 8765)
    monkeypatch.setattr(config_sync, "apply_text_atomically", lambda path, text: None)
    monkeypatch.setattr(config_sync, "apply_env_text", lambda cfg, env_text: False)
    monkeypatch.setattr(
        config_sync, "hot_update", lambda cfg, values: calls["hot_update"].append(dict(values))
    )
    monkeypatch.setattr(
        config_sync,
        "push_handler_patches",
        lambda cfg, patches: (
            calls["handler_patches"].append({k: dict(v) for k, v in patches.items()})
            or (
                [
                    f"blocks.{stage}.settings.{field}"
                    for stage, patch in patches.items()
                    for field in patch
                ],
                [],
            )
        ),
    )
    monkeypatch.setattr(
        config_sync, "restart_pipeline", lambda cfg: calls["restart"].append(cfg.supervisor_program)
    )
    return calls


class FakeClient:
    def __init__(self):
        self.reported = []
        self.acked = []

    def pull_config(self, token, machine_id, if_none_match, partial=True):
        return 200, {
            "yaml_text": YAML_TEXT,
            "etag": "e1",
            "config_version": "v1",
            "refused": [],
            "rendered_at": "",
        }

    def report(self, token, payload):
        self.reported.append(payload)

    def ack(self, token, payload):
        self.acked.append(payload)
        return {"ok": True}


def test_sync_config_mixed_batch_runs_hot_then_restart(settings, pipeline_io):
    """混批：hot 桶（blocks.vad.settings.thresh）与 restart 桶（voiceprint.device）都执行。"""
    client = FakeClient()
    result = sync_config(client, "token", settings)
    assert result == {"ok": True}

    # hot 桶：thresh 走 config/patch（vad），且 restart 也执行
    assert pipeline_io["handler_patches"] == [{"vad": {"thresh": "0.7"}}]  # mock 记录归一前的原始字符串（真函数内部按 FIELD_SPECS 归一为 float）
    assert pipeline_io["restart"] == ["pipeline"]
    # hot_update（会话通道）不应被调用：thresh 不是会话字段
    assert pipeline_io["hot_update"] == []

    values = client.reported[0]["values"]
    assert values["blocks.vad.settings.thresh"] == "0.7"
    assert values["integrations.voiceprint.device"] == "cuda"


def test_sync_config_allow_restart_false_still_applies_hot(settings, pipeline_io):
    """allow_restart=False（内嵌形态）：restart 桶如实登记不生效，hot 桶照常执行。

    回归：旧版 `if start_keys: ... elif hot_values` 会在含 start 键时跳过全部
    hot 下发；分段并行后 hot 不再被 restart 键阻塞。
    """
    client = FakeClient()
    sync_config(client, "token", settings, allow_restart=False)

    assert pipeline_io["handler_patches"] == [{"vad": {"thresh": "0.7"}}]  # mock 记录归一前的原始字符串（真函数内部按 FIELD_SPECS 归一为 float）
    assert pipeline_io["restart"] == []
    values = client.reported[0]["values"]
    assert values["blocks.vad.settings.thresh"] == "0.7"


def test_split_hot_values_routes_by_channel():
    session, patches, unmapped = split_hot_values(
        {
            "blocks.vad.settings.thresh": 0.7,
            "blocks.llm.settings.model_name": "deepseek-chat",
            "instructions": "be nice",
            "runtime.server.port": 8765,
        }
    )
    assert patches == {
        "vad": {"thresh": 0.7},
        "llm": {"model_name": "deepseek-chat"},
    }
    assert session == {"instructions": "be nice"}
    assert unmapped == ["runtime.server.port"]


def test_push_live_params_reports_partial_failure(settings, monkeypatch):
    monkeypatch.setattr(config_sync, "get_settings", lambda: SimpleNamespace(
        get_str=lambda key, default="": "",
    ))
    monkeypatch.setattr(config_sync, "pipeline_port", lambda cfg: 8765)
    pushed = {}

    def fake_hot_update(cfg, values):
        pushed["session"] = dict(values)

    def fake_push(cfg, patches):
        pushed["patches"] = {k: dict(v) for k, v in patches.items()}
        return (["blocks.vad.settings.thresh"], [("blocks.vad.settings.thresh", "out of range")])

    monkeypatch.setattr(config_sync, "hot_update", fake_hot_update)
    monkeypatch.setattr(config_sync, "push_handler_patches", fake_push)

    result = push_live_params(
        settings,
        {
            "blocks.vad.settings.thresh": 0.9,
            "instructions": "hi",
            "runtime.server.port": 8765,
        },
    )
    assert pushed["session"] == {"instructions": "hi"}
    assert pushed["patches"] == {"vad": {"thresh": 0.9}}
    assert result["updated"] == ["instructions", "blocks.vad.settings.thresh"]
    assert result["failed"] == [
        {"key": "blocks.vad.settings.thresh", "reason": "out of range"},
        {"key": "runtime.server.port", "reason": "unrouted"},
    ]
