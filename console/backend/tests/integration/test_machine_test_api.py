"""机器测试端点端到端：权限、404、simulate 与回执落库。"""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.base import utcnow
from app.db.database import get_db
from app.main import create_app
from app.models.bas_machine import BasMachine
from app.repositories.bas_user_repository import BasUserRepository
from app.services import bas_machine_service
from app.services.bas_machine_service import BasMachineCreate
from app.services.auth_service import hash_password

REPORT = {
    "connectivity": {"ok": True, "reachable": True, "error": ""},
    "pipeline": {"models": {"stt": "qwen3-asr"}, "params": {"stt.backend": "torch"}, "vram_gb": 2.0},
    "resources": {"cpu_pct": 21.0, "collected_at": "2026-11-29T00:00:00Z"},
    "deployment": {"runtime": {}, "declared": {}},
    "logs": {"sources": ["stdout"], "lines": 3, "bytes": 30, "uploaded": 3},
    "digest": "digest16",
    "reported_kinds": ["catalog"],
    "errors": {},
}


@pytest.fixture
def client(db_session, monkeypatch, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    BasUserRepository(db_session).create("alice", hash_password("correct-horse"), "admin")
    BasUserRepository(db_session).create("op", hash_password("correct-horse"), "operator")
    yield TestClient(app)


def _auth(client, username="alice"):
    tokens = client.post(
        "/api/v1/auth/login", json={"username": username, "password": "correct-horse"}
    ).json()["data"]
    return {"Authorization": f"Bearer {tokens['accessToken']}"}


def _machine(db_session, machine_id="node-a01"):
    bas_machine_service.create_bas_machine(
        db_session, BasMachineCreate(machineId=machine_id, addr="10.0.0.9"), actor="alice"
    )
    row = db_session.scalar(select(BasMachine).where(BasMachine.machine_id == machine_id))
    row.token_hash = "hash"
    row.last_seen_at = utcnow()
    db_session.commit()
    return row


def _machine_and_token(client, db_session, machine_id="node-a01"):
    _, code = bas_machine_service.create_bas_machine(
        db_session, BasMachineCreate(machineId=machine_id, addr="10.0.0.9"), actor="alice"
    )
    response = client.post(
        "/api/v1/agent/register",
        json={
            "register_code": code,
            "machine": {"machine_id": machine_id, "addr": "10.0.0.9"},
            "workloads": [],
        },
    )
    assert response.status_code == 200
    return response.json()["data"]["machine_token"]


def test_test_endpoint_returns_404_for_unknown_machine(client, db_session):
    response = client.post(
        "/api/v1/machines/ghost/test", json={"simulate": True}, headers=_auth(client)
    )
    assert response.status_code == 404


def test_operator_has_no_permission_to_test_machine(client, db_session):
    _machine(db_session)
    response = client.post(
        "/api/v1/machines/node-a01/test",
        json={"simulate": True},
        headers=_auth(client, "op"),
    )
    assert response.status_code == 403


def test_simulate_endpoint_returns_failed_diagnostic_steps(client, db_session):
    _machine(db_session)
    response = client.post(
        "/api/v1/machines/node-a01/test",
        json={"simulate": True, "timeoutMs": 2000},
        headers=_auth(client),
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["ok"] is False
    assert data["commandId"] == ""
    assert [step["key"] for step in data["steps"]] == [
        "registration", "handshake", "connectivity", "collection", "persist"
    ]
    assert [step["state"] for step in data["steps"][2:]] == ["fail", "fail", "fail"]


def test_test_endpoint_waits_for_receipt_and_persists_report(client, db_session, monkeypatch):
    from app.services import bas_machine_test_service

    _machine(db_session)

    async def replied(command_id, timeout_s):
        return {"ok": True, "result": REPORT, "error": ""}

    monkeypatch.setattr(bas_machine_test_service.command_waiter.command_waiter, "wait", replied)

    response = client.post(
        "/api/v1/machines/node-a01/test",
        json={"timeoutMs": 2000},
        headers=_auth(client),
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["ok"] is True
    assert data["commandId"]
    assert data["diagnostics"]["models"] == {"stt": "qwen3-asr"}
    assert data["diagnostics"]["paramsCount"] == 1
    row = db_session.scalar(select(BasMachine).where(BasMachine.machine_id == "node-a01"))
    assert row.cpu_pct == 21.0


def test_test_endpoint_end_to_end_through_real_agent_command_queue(client, db_session, monkeypatch):
    """真实链路：测试端点 → 命令队列 → agent 拉取 → 回执 → 等待器唤醒 → 落库。"""
    from app.services import bas_machine_test_service

    token = _machine_and_token(client, db_session)
    row = db_session.scalar(select(BasMachine).where(BasMachine.machine_id == "node-a01"))
    row.last_seen_at = utcnow()
    db_session.commit()
    agent_auth = {"Authorization": f"Bearer {token}"}
    waiter = bas_machine_test_service.command_waiter.command_waiter
    original_wait = waiter.wait

    async def wait_then_agent_receipt(command_id, timeout_s):
        pulled = await asyncio.to_thread(
            client.get, "/api/v1/agent/commands", headers=agent_auth
        )
        assert pulled.status_code == 200
        command = next(
            row for row in pulled.json()["data"] if row["command_id"] == command_id
        )
        assert command["kind"] == "machine_diagnose"
        reported = await asyncio.to_thread(
            client.post,
            f"/api/v1/agent/commands/{command_id}/report",
            json={"ok": True, "result": REPORT},
            headers=agent_auth,
        )
        assert reported.status_code == 200
        return await original_wait(command_id, timeout_s)

    monkeypatch.setattr(waiter, "wait", wait_then_agent_receipt)

    response = client.post(
        "/api/v1/machines/node-a01/test",
        json={"timeoutMs": 3000},
        headers=_auth(client),
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["ok"] is True
    assert data["commandId"]
    assert all(step["state"] == "pass" for step in data["steps"])
    row = db_session.scalar(select(BasMachine).where(BasMachine.machine_id == "node-a01"))
    assert row.cpu_pct == 21.0

