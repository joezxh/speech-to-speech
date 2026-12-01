"""deploy_agent_sync_service 单元测试：三路拉取降级、关联构建、落库与 latest。"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.models.bas_machine import BasMachine, OpsWorkload
from app.models.deploy_agent_sync_run import DeployAgentSyncRun
from app.models.mdl_registry import MdlCard
from app.models.ops_audit import OpsAudit
from app.repositories.bas_machine_repository import BasMachineRepository
from app.services import deploy_agent_sync_service as svc
from app.services import catalog_service


def _entry(stage: str, name: str) -> catalog_service.Entry:
    return catalog_service.Entry(stage=stage, backend=None, name=name, type="string", default="")


def _seed_machine(db, machine_id: str = "node-a01") -> None:
    BasMachineRepository(db).create(
        row=BasMachine(
            machine_id=machine_id,
            cluster_id="c01",
            state="running",
            registry_mode="manual",
            platform="gpu",
        )
    )
    db.commit()


def test_run_agent_sync_persists_run_and_builds_associations(db_session, monkeypatch):
    _seed_machine(db_session)
    # 注册模型 gpt-4；ghost-1 未注册 → missing.unregisteredModels
    db_session.add(MdlCard(model_id="gpt-4", name="GPT-4", kind="llm", version="1"))
    db_session.add(
        OpsWorkload(
            machine_id="node-a01",
            kind="pipeline",
            engine="s2s",
            model="gpt-4",
            state="running",
            params_json={"llm.model_name": "gpt-4", "weird.key": 1},
        )
    )
    db_session.add(
        OpsWorkload(
            machine_id="node-a01",
            kind="pipeline",
            engine="s2s",
            model="ghost-1",
            state="running",
            params_json={},
        )
    )
    db_session.commit()

    catalog = {"llm.model_name": _entry("llm", "model_name")}
    monkeypatch.setattr("app.services.publish_flow_service.entries", lambda: catalog)
    monkeypatch.setattr(svc, "_pull_pipeline_inspect", lambda db, mid, t: ({}, None))
    monkeypatch.setattr(
        svc,
        "_pull_model_sync",
        lambda db, mid, t: ({"degraded": [], "summary": {"added": [], "changed": [], "drift": []}}, None),
    )
    monkeypatch.setattr(svc, "_pull_machine_diagnose", lambda db, mid, t: ({}, None))

    run = svc.run_agent_sync(db_session, "node-a01", actor="alice", role="admin", timeout_s=5)

    assert run["machineId"] == "node-a01"
    # 有未注册模型 + 未映射参数 → 不是 ok
    assert run["status"] in ("partial",)
    assert run["missing"]["unregisteredModels"] == ["ghost-1"]
    assert run["missing"]["unmappedParams"] == ["weird.key"]
    models = {m["modelId"]: m for m in run["associations"]["models"]}
    assert models["gpt-4"]["inRegistry"] is True
    assert models["ghost-1"]["inRegistry"] is False
    params = {p["key"]: p for p in run["associations"]["params"]}
    assert params["llm.model_name"]["inCatalog"] is True
    assert params["llm.model_name"]["scope"] == "model"
    assert params["weird.key"]["inCatalog"] is False
    # 落库
    row = db_session.scalar(
        select(DeployAgentSyncRun).where(DeployAgentSyncRun.machine_id == "node-a01")
    )
    assert row is not None and row.id == run["id"]
    assert row.actor == "alice"
    # 审计
    audit = db_session.scalar(
        select(OpsAudit).where(OpsAudit.action == "machine.agent_sync")
    )
    assert audit is not None and audit.actor == "alice"
    # latest_run 命中
    latest = svc.latest_run(db_session, "node-a01")
    assert latest is not None and latest["id"] == run["id"]


def test_run_agent_sync_all_degraded_yields_failed(db_session, monkeypatch):
    _seed_machine(db_session)
    monkeypatch.setattr("app.services.publish_flow_service.entries", lambda: {})
    monkeypatch.setattr(svc, "_pull_pipeline_inspect", lambda db, mid, t: (None, "agent_timeout"))
    monkeypatch.setattr(svc, "_pull_model_sync", lambda db, mid, t: (None, "agent_timeout"))
    monkeypatch.setattr(svc, "_pull_machine_diagnose", lambda db, mid, t: (None, "agent_timeout"))

    run = svc.run_agent_sync(db_session, "node-a01", actor="alice", role="admin")
    assert run["status"] == "failed"
    assert run["degraded"] == {
        "pipelineInspect": "agent_timeout",
        "modelSync": "agent_timeout",
        "machineDiagnose": "agent_timeout",
    }
    assert len(run["errors"]) == 3


def test_run_agent_sync_clean_yields_ok(db_session, monkeypatch):
    _seed_machine(db_session)
    db_session.add(MdlCard(model_id="gpt-4", name="GPT-4", kind="llm", version="1"))
    db_session.add(
        OpsWorkload(
            machine_id="node-a01",
            kind="pipeline",
            engine="s2s",
            model="gpt-4",
            state="running",
            params_json={},
        )
    )
    db_session.commit()
    monkeypatch.setattr("app.services.publish_flow_service.entries", lambda: {})
    monkeypatch.setattr(svc, "_pull_pipeline_inspect", lambda db, mid, t: ({}, None))
    monkeypatch.setattr(
        svc, "_pull_model_sync",
        lambda db, mid, t: ({"degraded": [], "summary": {"added": [], "changed": [], "drift": []}}, None),
    )
    monkeypatch.setattr(svc, "_pull_machine_diagnose", lambda db, mid, t: ({}, None))

    run = svc.run_agent_sync(db_session, "node-a01", actor="alice")
    assert run["status"] == "ok"
    assert run["missing"] == {"unregisteredModels": [], "unregisteredServices": [], "unmappedParams": []}


def test_run_agent_sync_unknown_machine_raises(db_session):
    with pytest.raises(KeyError):
        svc.run_agent_sync(db_session, "nope", actor="alice")


def test_latest_run_returns_none_when_empty(db_session):
    _seed_machine(db_session)
    assert svc.latest_run(db_session, "node-a01") is None
