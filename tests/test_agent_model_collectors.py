"""agent 模型采集器与刷新/校验命令（TDD RED → GREEN）。"""

from __future__ import annotations

from types import SimpleNamespace

from speech_to_speech.agent import commands, pipeline_inspect

CARDS = {"generatedAt": "t1", "pipelineVersion": "v1", "cards": [{"id": "m1"}], "backends": []}
WORKLOADS = [
    {
        "kind": "pipeline", "engine": "qwen3", "model": "m1", "port": 8765,
        "listen": "0.0.0.0:8765", "public_addr": "10.0.0.9:8765", "params": {"chunk": 4},
    }
]


class FakeEngine:
    def get_model_cards(self):
        return CARDS

    def get_catalog(self):
        return {"constraints": []}


class FakeConsole:
    def __init__(self):
        self.cards = None
        self.deployments = None

    def report_model_cards(self, token, payload):
        self.cards = payload
        return {"accepted": True}

    def report_model_deployments(self, token, payload):
        self.deployments = payload
        return {"accepted": True}


def test_collect_model_cards_uses_engine_snapshot():
    assert pipeline_inspect.collect_model_cards(FakeEngine()) == CARDS


def test_collect_model_deployments_comes_from_effective_workloads(monkeypatch):
    monkeypatch.setattr(pipeline_inspect.collectors, "collect_workloads", lambda settings, **kw: WORKLOADS)
    settings = SimpleNamespace()

    result = pipeline_inspect.collect_model_deployments(settings)

    assert result["deployments"][0]["service_id"] == "10.0.0.9:8765"
    assert result["deployments"][0]["model_card_id"] == "m1"
    assert result["deployments"][0]["startup_params"] == {"chunk": 4}


def test_refresh_commands_report_engine_snapshots(monkeypatch):
    settings = SimpleNamespace()
    monkeypatch.setattr(
        commands.engine_client.EngineClient, "from_settings", classmethod(lambda cls, cfg: FakeEngine())
    )
    monkeypatch.setattr(
        commands.pipeline_inspect, "collect_model_deployments", lambda cfg: {"deployments": []}
    )
    console = FakeConsole()

    ok1, _, err1 = commands.execute({"kind": "refresh_model_cards", "payload": {}}, settings, console, "tok")
    ok2, _, err2 = commands.execute({"kind": "refresh_model_deployments", "payload": {}}, settings, console, "tok")

    assert (ok1, err1) == (True, "")
    assert (ok2, err2) == (True, "")
    assert console.cards == CARDS
    assert console.deployments == {"deployments": []}


def test_verify_service_uses_health_probe(monkeypatch):
    monkeypatch.setattr(commands, "_health_check", lambda settings, service_id: (True, {"ok": True}, ""))

    ok, result, error = commands.execute(
        {"kind": "verify_service", "payload": {"service_id": "svc-1"}},
        SimpleNamespace(), FakeConsole(), "tok",
    )

    assert (ok, result, error) == (True, {"ok": True, "service_id": "svc-1"}, "")
