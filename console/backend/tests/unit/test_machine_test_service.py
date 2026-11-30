"""机器测试编排：注册态 + agent 诊断回执 → 复用现有表落库（TDD）。"""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401 - 注册 Base.metadata 全部表
from app.db.base import Base, utcnow
from app.models.bas_machine import BasMachine, OpsWorkload
from app.models.ops_audit import OpsAudit
from app.services import bas_machine_service, bas_machine_test_service
from app.services.bas_machine_service import BasMachineCreate, BasWorkloadIn

REPORT = {
    "connectivity": {"ok": True, "reachable": True, "error": ""},
    "pipeline": {
        "models": {"stt": "qwen3-asr"},
        "params": {"stt.backend": "torch", "runtime.x": 1},
        "vram_gb": 4.0,
    },
    "resources": {
        "cpu_pct": 30.0,
        "mem_pct": 55.0,
        "gpu_util_pct": 60,
        "pipeline_vram_gb": 4.0,
        "collected_at": "2026-11-29T00:00:00Z",
    },
    "deployment": {"runtime": {"a": 1}, "declared": {"b": 2}},
    "logs": {"sources": ["stdout"], "lines": 10, "bytes": 200, "uploaded": 10},
    "digest": "digest16",
    "reported_kinds": ["catalog", "graph", "engine_info"],
    "errors": {},
}


@pytest.fixture
def db_session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}", future=True)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, future=True)
    session = factory()
    try:
        yield session
    finally:
        session.close()


def _machine(db_session, machine_id="m-01", *, registered=True):
    machine, _ = bas_machine_service.create_bas_machine(
        db_session,
        BasMachineCreate(machineId=machine_id, addr="10.0.0.9"),
        actor="alice",
    )
    if registered:
        row = db_session.scalar(select(BasMachine).where(BasMachine.machine_id == machine_id))
        row.token_hash = "token-hash"
        row.last_seen_at = utcnow()
        db_session.commit()
    return machine


def test_apply_diagnostics_writes_resources_and_patches_workload_without_touching_declaration(db_session):
    _machine(db_session)
    bas_machine_service.upsert_ops_workloads(
        db_session,
        "m-01",
        [BasWorkloadIn(kind="pipeline", model="declared-model", listenAddr="127.0.0.1:8765", note="manual")],
        actor="alice",
    )

    result = bas_machine_test_service.apply_diagnostics(db_session, "m-01", REPORT)

    row = db_session.scalar(select(BasMachine).where(BasMachine.machine_id == "m-01"))
    assert row.cpu_pct == 30.0
    assert row.gpu_util_pct == 60
    assert row.collected_at == "2026-11-29T00:00:00Z"
    assert row.deployment_json == REPORT["deployment"]

    workload = db_session.scalar(select(OpsWorkload).where(OpsWorkload.machine_id == "m-01"))
    assert workload.model == "qwen3-asr"
    assert workload.params_json["models"] == {"stt": "qwen3-asr"}
    assert workload.params_json["stt.backend"] == "torch"
    assert workload.vram_gb == 4.0
    assert workload.listen_addr == "127.0.0.1:8765"
    assert workload.note == "manual"
    assert result["workloads"] == 1

    audit = db_session.scalar(
        select(OpsAudit).where(OpsAudit.action == "machine.test.apply")
    )
    assert audit is not None
    assert audit.profile == "m-01"


def test_workload_patches_keep_existing_service_model_and_only_take_matching_params():
    rows = [BasWorkloadIn(kind="asr", model="manual-asr", port=8011)]

    patches = bas_machine_test_service.workload_patches(rows, REPORT)

    patch = patches[("asr", 8011)]
    assert "model" not in patch
    assert patch["params_json"] == {"backend": "torch"}
    assert "vram_gb" not in patch


def test_workload_model_can_hold_long_joined_names_up_to_512():
    long_name = "qwen3-asr-" + "x" * 280
    rows = [BasWorkloadIn(kind="pipeline", port=None)]
    report = {"pipeline": {"models": {"stt": long_name}, "params": {}, "vram_gb": None}}

    patch = bas_machine_test_service.workload_patches(rows, report)[("pipeline", None)]

    assert patch["model"] == long_name
    assert len(patch["model"]) > 128
    assert len(BasWorkloadIn(model=long_name).model) > 128

    oversized = {"pipeline": {"models": {"stt": "a" * 300, "tts": "b" * 300}, "params": {}}}
    capped = bas_machine_test_service.workload_patches([BasWorkloadIn(kind="pipeline")], oversized)
    assert len(capped[("pipeline", None)]["model"]) == bas_machine_test_service.MODEL_FIELD_MAX


def test_run_test_simulate_never_issues_command(db_session, monkeypatch):
    _machine(db_session)

    def unexpected(*args, **kwargs):
        raise AssertionError("simulate must not issue a command")

    monkeypatch.setattr(bas_machine_test_service.machine_command_service, "issue", unexpected)

    result = asyncio.run(
        bas_machine_test_service.run_test(db_session, "m-01", actor="alice", simulate=True)
    )

    assert result["ok"] is False
    assert result["commandId"] == ""
    assert result["error"] == "simulated agent failure"
    assert [step["key"] for step in result["steps"]] == [
        "registration", "handshake", "connectivity", "collection", "persist"
    ]
    assert result["steps"][2]["state"] == "fail"
    assert result["diagnostics"] is None


def test_run_test_timeout_reports_unreachable_without_writing_snapshot(db_session, monkeypatch):
    _machine(db_session)
    monkeypatch.setattr(
        bas_machine_test_service.machine_command_service,
        "issue",
        lambda *args, **kwargs: {"command_id": "cmd-timeout"},
    )

    async def no_reply(command_id, timeout_s):
        return None

    monkeypatch.setattr(bas_machine_test_service.command_waiter.command_waiter, "wait", no_reply)

    result = asyncio.run(
        bas_machine_test_service.run_test(db_session, "m-01", actor="alice", timeout_s=1.0)
    )

    assert result["ok"] is False
    assert result["commandId"] == "cmd-timeout"
    assert result["error"] == "agent timeout"
    assert result["steps"][2]["state"] == "fail"
    assert result["steps"][4]["state"] == "fail"
    assert db_session.scalar(select(BasMachine).where(BasMachine.machine_id == "m-01")).cpu_pct is None


def test_run_test_success_persists_report_and_returns_diagnostic_detail(db_session, monkeypatch):
    _machine(db_session)
    bas_machine_service.upsert_ops_workloads(
        db_session,
        "m-01",
        [BasWorkloadIn(kind="pipeline", port=None)],
        actor="alice",
    )
    monkeypatch.setattr(
        bas_machine_test_service.machine_command_service,
        "issue",
        lambda *args, **kwargs: {"command_id": "cmd-ok"},
    )

    async def replied(command_id, timeout_s):
        return {"ok": True, "result": REPORT, "error": ""}

    monkeypatch.setattr(bas_machine_test_service.command_waiter.command_waiter, "wait", replied)

    result = asyncio.run(
        bas_machine_test_service.run_test(db_session, "m-01", actor="alice", timeout_s=2.0)
    )

    assert result["ok"] is True
    assert result["error"] == ""
    assert result["commandId"] == "cmd-ok"
    assert all(step["state"] == "pass" for step in result["steps"])
    assert result["diagnostics"]["connectivity"]["ok"] is True
    assert result["diagnostics"]["models"] == {"stt": "qwen3-asr"}
    assert result["diagnostics"]["paramsCount"] == 2
    assert result["diagnostics"]["logs"]["uploaded"] == 10
    row = db_session.scalar(select(BasMachine).where(BasMachine.machine_id == "m-01"))
    assert row.cpu_pct == 30.0
    audit = db_session.scalar(select(OpsAudit).where(OpsAudit.action == "machine.test"))
    assert audit is not None and audit.request_id == "cmd-ok"


def test_run_test_partial_report_still_persists_and_marks_failed_section(db_session, monkeypatch):
    _machine(db_session)
    monkeypatch.setattr(
        bas_machine_test_service.machine_command_service,
        "issue",
        lambda *args, **kwargs: {"command_id": "cmd-partial"},
    )
    partial = {
        **REPORT,
        "connectivity": {"ok": False, "reachable": False, "error": "pipeline down"},
        "errors": {"engine_info": "RuntimeError: down"},
    }

    async def replied(command_id, timeout_s):
        return {"ok": False, "result": partial, "error": "engine_info"}

    monkeypatch.setattr(bas_machine_test_service.command_waiter.command_waiter, "wait", replied)

    result = asyncio.run(
        bas_machine_test_service.run_test(db_session, "m-01", actor="alice", timeout_s=2.0)
    )

    assert result["ok"] is False
    assert result["steps"][2]["state"] == "fail"
    assert result["steps"][3]["state"] == "pass"
    assert result["steps"][4]["state"] == "pass"
    assert result["diagnostics"]["errors"]["engine_info"] == "RuntimeError: down"
