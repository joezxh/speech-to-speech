"""agent 引擎内省：采集、摘要、命令处理与鉴权失败（TDD RED → GREEN）。"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from speech_to_speech.agent import commands, embedded, engine_client, pipeline_inspect
from speech_to_speech.agent.collectors import Usage

CATALOG = {
    "engine_version": "1.2.3",
    "constraints": [{"kind": "supported_schema", "value": [1, 2]}],
    "node_types": [],
}
GRAPH = {"spec_hash": "abc123", "boot_id": "boot-1", "schema_version": 2}
ENGINE = {"capabilities": {"pipelines": []}, "pool": {"size": 1, "in_use": 0}}


class FakeEngineClient:
    def get_catalog(self):
        return CATALOG

    def get_graph(self):
        return GRAPH

    def get_engine_info(self):
        return ENGINE

    def validate(self, yaml_text, environ=None):
        return {"ok": True, "yaml_text": yaml_text, "environ": environ or {}, "diagnostics": []}


class FakeConsoleClient:
    def __init__(self):
        self.pipeline_reports = []

    def report_pipeline(self, token, body):
        self.pipeline_reports.append((token, body))
        return {"accepted": True}


@pytest.fixture
def settings():
    return SimpleNamespace(
        declaration_file="/nonexistent/agent.yaml",
        target_yaml="/nonexistent/prod.yaml",
        supervisor_program="pipeline",
        supervisor_socket="/nonexistent/supervisor.sock",
    )


def test_collectors_return_engine_payloads_without_fabrication():
    client = FakeEngineClient()

    assert pipeline_inspect.collect_catalog(client) == CATALOG
    assert pipeline_inspect.collect_graph(client) == GRAPH
    assert pipeline_inspect.collect_engine_info(client) == ENGINE


def test_pipeline_digest_is_stable_and_changes_with_spec_hash():
    first = pipeline_inspect.pipeline_digest(CATALOG, GRAPH)
    second = pipeline_inspect.pipeline_digest(CATALOG, dict(GRAPH))
    changed = pipeline_inspect.pipeline_digest(CATALOG, {**GRAPH, "spec_hash": "different"})

    assert len(first) == 16
    assert first == second
    assert first != changed


def test_engine_client_requires_internal_token_and_sends_it_when_present(monkeypatch):
    monkeypatch.delenv("S2S_INTERNAL_TOKEN", raising=False)
    client = engine_client.EngineClient(port=8765)
    with pytest.raises(RuntimeError, match="S2S_INTERNAL_TOKEN"):
        client.get_catalog()

    monkeypatch.setenv("S2S_INTERNAL_TOKEN", "secret")
    seen = {}

    def fake_get(url, *, headers, timeout):
        seen.update(url=url, headers=headers, timeout=timeout)
        return SimpleNamespace(status_code=200, raise_for_status=lambda: None, json=lambda: CATALOG)

    monkeypatch.setattr(engine_client.httpx, "get", fake_get)
    assert engine_client.EngineClient(port=8765).get_catalog() == CATALOG
    assert seen["url"] == "http://127.0.0.1:8765/internal/catalog"
    assert seen["headers"]["Authorization"] == "Bearer secret"


def test_pipeline_inspect_command_reports_each_engine_kind(settings, monkeypatch):
    monkeypatch.setattr(
        commands.engine_client.EngineClient, "from_settings", classmethod(lambda cls, cfg: FakeEngineClient())
    )
    console = FakeConsoleClient()

    ok, result, error = commands.execute(
        {"kind": "pipeline_inspect", "payload": {}}, settings, console, "token"
    )

    assert ok and error == ""
    assert result["kinds"] == ["catalog", "graph", "engine_info"]
    assert [body["kind"] for _, body in console.pipeline_reports] == [
        "catalog",
        "graph",
        "engine_info",
    ]
    assert {body["pipeline_digest"] for _, body in console.pipeline_reports} == {result["pipeline_digest"]}


def test_pipeline_validate_command_returns_engine_result(settings, monkeypatch):
    monkeypatch.setattr(
        commands.engine_client.EngineClient, "from_settings", classmethod(lambda cls, cfg: FakeEngineClient())
    )

    ok, result, error = commands.execute(
        {"kind": "pipeline_validate", "payload": {"yaml_text": "blocks: {}"}},
        settings,
        FakeConsoleClient(),
        "token",
    )

    assert (ok, error) == (True, "")
    assert result["yaml_text"] == "blocks: {}"


def test_machine_diagnosis_collects_every_section_with_masked_params_and_logs(
    tmp_path, settings, monkeypatch
):
    prod = tmp_path / "prod.yaml"
    prod.write_text(
        "blocks:\n  stt:\n    backend: torch\n    settings:\n      model_name: qwen3-asr\n"
        "      api_key: super-secret\n",
        encoding="utf-8",
    )
    settings.target_yaml = str(prod)
    log = tmp_path / "pipeline-stdout.log"
    log.write_text("api_key=sk-abcdefghij\nsafe line\n", encoding="utf-8")
    settings.pipeline_log = str(log)
    settings.container_log_max_lines = 10
    monkeypatch.setattr(
        pipeline_inspect, "collect_node_metrics", lambda: {"cpu_pct": 5.0, "pipeline_vram_gb": 1.5}
    )

    data = pipeline_inspect.collect_machine_diagnosis(settings, engine=FakeEngineClient())

    assert data["connectivity"]["ok"] is True
    assert data["digest"] == pipeline_inspect.pipeline_digest(CATALOG, GRAPH)
    assert data["pipeline"]["models"] == {"stt": "qwen3-asr"}
    assert data["pipeline"]["params"]["stt.api_key"] == "***"
    assert data["pipeline"]["vram_gb"] == 1.5
    assert data["resources"]["cpu_pct"] == 5.0
    assert data["logs"]["lines"] == 2
    assert all("sk-abcdefghij" not in line for row in data["log_rows"] for line in row["lines"])
    assert "***" in data["log_rows"][0]["lines"][0]
    assert data["errors"] == {}


def test_machine_diagnosis_keeps_partial_sections_when_one_collector_fails(
    settings, monkeypatch
):
    monkeypatch.setattr(
        pipeline_inspect,
        "collect_node_metrics",
        lambda: (_ for _ in ()).throw(RuntimeError("nvidia-smi missing")),
    )
    monkeypatch.setattr(
        pipeline_inspect,
        "collect_container_logs",
        lambda cfg: (_ for _ in ()).throw(OSError("log rotated")),
    )

    data = pipeline_inspect.collect_machine_diagnosis(settings, engine=FakeEngineClient())

    assert data["connectivity"]["ok"] is True
    assert data["resources"] == {}
    assert data["logs"]["ok"] is False
    assert "resources" in data["errors"]
    assert "logs" in data["errors"]


def test_heartbeat_body_includes_pipeline_digest(monkeypatch):
    monkeypatch.setattr(
        embedded.pipeline_inspect,
        "collect_node_metrics",
        lambda: {"pipeline_vram_gb": None, "gpu_name": None},
    )
    monkeypatch.setattr(embedded.pipeline_inspect, "collect_deployment_params", lambda settings: {})
    monkeypatch.setattr(embedded.collectors, "collect_workloads", lambda settings, **kwargs: [])
    monkeypatch.setattr(embedded.pipeline_inspect, "collect_pipeline_digest", lambda settings: "digest16")
    agent = embedded.EmbeddedAgent(
        SimpleNamespace(
            console_url="", register_code="", token_file="", machine_id="m-01",
            target_yaml="", declaration_file="", container_log_max_lines=10,
        )
    )

    body = agent._heartbeat_body(Usage(), 1)

    assert body["pipeline_digest"] == "digest16"
