"""机器命令队列服务：下发/抢占/回执/过期状态机（TDD RED → GREEN）。"""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401 - 注册全部表
from app.db.base import Base, utcnow
from app.models.bas_machine import BasMachine
from app.models.ops_audit import OpsAudit
from app.services import machine_command_service as svc


@pytest.fixture
def db_session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}", future=True)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, future=True)()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def machines(db_session):
    db_session.add_all([BasMachine(machine_id="m-01"), BasMachine(machine_id="m-02")])
    db_session.commit()


def test_issue_persists_pending_command_with_audit_and_expiry(db_session, machines):
    row = svc.issue(db_session, "m-01", "reboot", actor="alice")

    assert row["status"] == "pending"
    assert row["machine_id"] == "m-01"
    assert row["kind"] == "reboot"
    assert row["expires_at"] > utcnow()
    assert db_session.scalar(
        select(OpsAudit).where(OpsAudit.action == "machine.command.issue")
    ).actor == "alice"


def test_issue_rejects_unknown_kind(db_session, machines):
    with pytest.raises(ValueError, match="unsupported"):
        svc.issue(db_session, "m-01", "rm -rf", actor="alice")


def test_machine_diagnose_is_allowed_with_longer_ttl(db_session, machines):
    assert "machine_diagnose" in svc.KINDS
    assert svc.TTL_BY_KIND["machine_diagnose"] >= 30

    row = svc.issue(db_session, "m-01", "machine_diagnose", actor="alice")
    assert row["kind"] == "machine_diagnose"
    assert (row["expires_at"] - utcnow()).total_seconds() > 30


def test_issue_rejects_unknown_machine(db_session, machines):
    with pytest.raises(KeyError):
        svc.issue(db_session, "missing", "reboot", actor="alice")


def test_issue_rejects_duplicate_active_command(db_session, machines):
    svc.issue(db_session, "m-01", "reboot", actor="alice")
    with pytest.raises(ValueError, match="in_flight"):
        svc.issue(db_session, "m-01", "reboot", actor="alice")


def test_poll_claims_only_pending_commands_for_its_machine(db_session, machines):
    svc.issue(db_session, "m-01", "reboot", actor="alice")
    svc.issue(db_session, "m-01", "health_check", actor="alice")
    svc.issue(db_session, "m-02", "reboot", actor="alice")

    claimed = svc.poll(db_session, "m-01", limit=1)

    assert len(claimed) == 1
    assert claimed[0]["kind"] in {"reboot", "health_check"}
    assert svc.poll(db_session, "m-01")[0]["kind"] != claimed[0]["kind"]
    assert [c["kind"] for c in svc.poll(db_session, "m-02")] == ["reboot"]


def test_report_moves_dispatched_command_to_succeeded_with_result(db_session, machines):
    svc.issue(db_session, "m-01", "health_check", actor="alice")
    claimed = svc.poll(db_session, "m-01")[0]
    row = svc.report(
        db_session,
        "m-01",
        claimed["command_id"],
        ok=True,
        result={"service": "asr", "reachable": True},
    )

    assert row["status"] == "succeeded"
    assert row["result"] == {"service": "asr", "reachable": True}
    assert svc.poll(db_session, "m-01") == []


def test_report_rejects_wrong_machine(db_session, machines):
    svc.issue(db_session, "m-01", "reboot", actor="alice")
    claimed = svc.poll(db_session, "m-01")[0]
    with pytest.raises(PermissionError):
        svc.report(db_session, "m-02", claimed["command_id"], ok=True, result={})


def test_expire_stale_marks_old_commands_and_poll_skips_them(db_session, machines):
    svc.issue(db_session, "m-01", "reboot", actor="alice")
    row = db_session.scalars(select(svc.OpsMachineCommand)).one()
    row.expires_at = utcnow() - timedelta(seconds=1)
    db_session.commit()

    assert svc.expire_stale(db_session) == 1
    assert svc.poll(db_session, "m-01") == []
    assert svc.list_for_machine(db_session, "m-01")[0]["status"] == "expired"


def test_model_reload_uses_long_ttl_and_persists_payload(db_session, machines):
    payload = {
        "modules": ["asr", "tts"],
        "scope": "unit",
        "unitIndex": 1,
        "drain": True,
        "drainTimeoutMs": 8000,
    }
    row = svc.issue(db_session, "m-01", "model_reload", actor="alice", payload=payload)

    assert row["status"] == "pending"
    assert row["payload"] == payload
    assert (row["expires_at"] - utcnow()).total_seconds() >= svc.TTL_BY_KIND["model_reload"] - 5


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"modules": []},
        {"modules": ["gpu"]},
        {"modules": ["asr", "bogus"]},
        {"modules": "asr"},
    ],
)
def test_model_reload_rejects_invalid_modules(db_session, machines, payload):
    with pytest.raises(ValueError, match="modules"):
        svc.issue(db_session, "m-01", "model_reload", actor="alice", payload=payload)


def test_model_reload_rejects_unit_scope_without_unit_index(db_session, machines):
    with pytest.raises(ValueError, match="unitIndex"):
        svc.issue(
            db_session,
            "m-01",
            "model_reload",
            actor="alice",
            payload={"modules": ["asr"], "scope": "unit"},
        )


@pytest.mark.parametrize(
    "kind,expected_ttl",
    [
        ("pipeline_inspect", 120),
        ("pipeline_validate", 30),
        ("refresh_model_cards", 120),
        ("refresh_model_deployments", 120),
        ("verify_service", 120),
        ("verify_model", 120),
        ("sessions_update", 120),
    ],
)
def test_agent_channel_kinds_are_issuable_with_expected_ttl(db_session, machines, kind, expected_ttl):
    row = svc.issue(db_session, "m-01", kind, actor="alice")

    assert row["kind"] == kind
    assert row["status"] == "pending"
    assert (row["expires_at"] - utcnow()).total_seconds() >= expected_ttl - 5