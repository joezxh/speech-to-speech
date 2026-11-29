"""pipeline 快照同步服务：幂等上报、摘要比对、请求内省降级（TDD RED → GREEN）。"""

from __future__ import annotations

import pytest

from app.models.param_instance import ParamInstance
from app.models.pipeline_engine_snapshot import ParamPipelineEngineSnapshot
from app.services import machine_service, pipeline_agent_sync_service as sync
from app.services.machine_service import MachineCreate


@pytest.fixture
def wired(db_session):
    _, code = machine_service.create_machine(
        db_session, MachineCreate(machineId="node-a01", addr="10.0.0.9"), actor="alice"
    )
    db_session.add(
        ParamInstance(
            instance_id="inst-01", base_url="http://10.0.0.9:8000", machine_id="node-a01"
        )
    )
    db_session.commit()
    return code


def test_handle_report_upserts_snapshot_by_kind(db_session, wired):
    first = sync.handle_report(
        db_session,
        "node-a01",
        "catalog",
        "digest-1",
        {"generatedAt": "t1", "pipelineVersion": "v1", "cards": []},
    )
    sync.handle_report(db_session, "node-a01", "graph", "digest-1", {"spec_hash": "s1"})
    sync.handle_report(db_session, "node-a01", "engine_info", "digest-1", {"pool": {}})
    sync.handle_report(db_session, "node-a01", "catalog", "digest-1", {"generatedAt": "t2", "cards": []})

    rows = db_session.query(ParamPipelineEngineSnapshot).all()
    assert len(rows) == 1
    assert first["machine_id"] == "node-a01"
    assert rows[0].catalog["generatedAt"] == "t2"
    assert rows[0].graph["spec_hash"] == "s1"
    assert rows[0].engine_info["pool"] == {}
    assert rows[0].digest == "digest-1"


def test_handle_report_rejects_unknown_kind(db_session, wired):
    from app.core.errors import ApiError

    with pytest.raises(ApiError, match="unknown kind"):
        sync.handle_report(db_session, "node-a01", "bogus", "d", {})


def test_digest_matches_requires_stored_snapshot(db_session, wired):
    assert sync.digest_matches(db_session, "inst-01", "digest-1") is False
    sync.handle_report(db_session, "node-a01", "catalog", "digest-1", {"cards": []})

    assert sync.digest_matches(db_session, "inst-01", "digest-1") is True
    assert sync.digest_matches(db_session, "inst-01", "digest-2") is False
    assert sync.digest_matches(db_session, "missing", "digest-1") is False


def test_on_heartbeat_only_issues_command_on_digest_change(db_session, wired, monkeypatch):
    issued = []
    monkeypatch.setattr(
        sync.machine_command_service,
        "issue",
        lambda db, machine_id, kind, **kwargs: issued.append((machine_id, kind)) or {"command_id": "cmd-1"},
    )
    sync.handle_report(db_session, "node-a01", "catalog", "digest-1", {"cards": []})

    sync.on_heartbeat(db_session, "node-a01", "digest-1")
    sync.on_heartbeat(db_session, "node-a01", "digest-2")

    assert issued == [("node-a01", "pipeline_inspect")]


def test_request_inspect_waits_for_agent_report(db_session, wired, monkeypatch):
    async def fake_wait(command_id, timeout_s):
        assert command_id == "cmd-1"
        return {"ok": True, "result": {"pipeline_digest": "d1"}}

    monkeypatch.setattr(sync.machine_command_service, "issue", lambda *a, **k: {"command_id": "cmd-1"})
    monkeypatch.setattr(sync.command_waiter.command_waiter, "wait", fake_wait)

    result = sync.request_inspect(db_session, "inst-01")

    assert result == {"ok": True, "degraded": False, "result": {"pipeline_digest": "d1"}}


def test_request_inspect_degrades_on_timeout_and_unregistered(db_session, wired, monkeypatch):
    async def timeout(command_id, timeout_s):
        return None

    monkeypatch.setattr(sync.machine_command_service, "issue", lambda *a, **k: {"command_id": "cmd-1"})
    monkeypatch.setattr(sync.command_waiter.command_waiter, "wait", timeout)

    assert sync.request_inspect(db_session, "inst-01") == {
        "ok": False,
        "degraded": True,
        "reason": "agent_timeout",
    }
    assert sync.request_inspect(db_session, "no-such-instance") == {
        "ok": False,
        "degraded": True,
        "reason": "instance_not_registered",
    }


def test_run_engine_validate_returns_none_on_timeout(db_session, wired, monkeypatch):
    async def timeout(command_id, timeout_s):
        return None

    monkeypatch.setattr(sync.machine_command_service, "issue", lambda *a, **k: {"command_id": "cmd-2"})
    monkeypatch.setattr(sync.command_waiter.command_waiter, "wait", timeout)

    assert sync.run_engine_validate(db_session, "inst-01", "blocks: {}") is None
