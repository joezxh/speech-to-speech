"""Task 2: POST /machines/{id}/pipelines/{instance_id}/pull agent 拉取集成测试。

monkeypatch command_waiter.wait 来模拟成功/超时；route async def 由 FastAPI TestClient 自动处理。
"""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models.bas_instance import BasInstance
from app.models.bas_machine import BasMachine
from app.repositories.bas_machine_repository import BasMachineRepository
from app.repositories.bas_user_repository import BasUserRepository
from app.services.auth_service import hash_password
from app.services.bas_machine_service import BasMachineCreate, create_bas_machine
from app.services import command_waiter as waiter_module

PULL_URL = lambda m, i: f"/api/v1/machines/{m}/pipelines/{i}/pull"


def _auth(client, username="alice"):
    tok = client.post(
        "/api/v1/auth/login", json={"username": username, "password": "correct-horse"}
    ).json()["data"]
    return {"Authorization": f"Bearer {tok['accessToken']}"}


def _prepare_machine_and_instance(db_session, *, machine_id="node-a01", instance_id="inst-01"):
    """seed 机器 + 绑定实例；不依赖 agent register——pull 端点只校验绑定关系。"""
    repo = BasMachineRepository(db_session)
    repo.create(
        row=BasMachine(
            machine_id=machine_id,
            cluster_id="c01",
            state="pending_register",
            registry_mode="manual",
            platform="gpu",
        )
    )
    db_session.add(
        BasInstance(
            instance_id=instance_id,
            machine_id=machine_id,
            base_url="http://localhost:8080",
            cluster_id="default",
            enabled=True,
        )
    )
    db_session.commit()


def test_pull_success_returns_aggregate(client, db_session, monkeypatch):
    """waiter 成功返回 report → 200 + ok=true + degraded=false + 含 pipeline/deployment。"""
    _prepare_machine_and_instance(db_session)
    replied = {"connectivity": {"ok": True}, "pipeline": {"models": {"stt": "whisper"}, "params": {"x": 1}}, "deployment": {"runtime": {}, "declared": {}}}
    async def fake_wait(*args, **kwargs): return replied
    monkeypatch.setattr(waiter_module.command_waiter, "wait", fake_wait)

    headers = _auth(client)
    resp = client.post(PULL_URL("node-a01", "inst-01"), headers=headers)
    assert resp.status_code == 200
    body = resp.json()["data"]
    assert body["ok"] is True
    assert body["degraded"] is False
    assert body["result"]["pipeline"]["models"] == {"stt": "whisper"}
    assert body["command_id"]
    # snapshot 字段（PipeEngineSnapshot）在新库里是空的也 OK（null 或缺失均可）
    assert "snapshot" in body


def test_pull_instance_not_on_machine_returns_404(client, db_session):
    """机器 A01，实例绑 A02 → 404；且错误信息不泄露 A02 数据。"""
    _prepare_machine_and_instance(db_session, machine_id="node-a01", instance_id="inst-01")
    # 再加一台机器绑定同一 instance_id（模拟实例实际在 A02）
    repo = BasMachineRepository(db_session)
    repo.create(row=BasMachine(machine_id="node-a02", state="pending_register", registry_mode="manual", platform="gpu"))
    db_session.query(BasInstance).filter_by(instance_id="inst-01").first().machine_id = "node-a02"
    db_session.commit()

    headers = _auth(client)
    resp = client.post(PULL_URL("node-a01", "inst-01"), headers=headers)
    assert resp.status_code == 404
    err = resp.json()
    assert err["code"] == "instance_not_bound_to_machine"
    assert "A02" not in err["message"]  # 不泄露其它机器 ID


def test_pull_timeout_degraded_not_5xx(client, db_session, monkeypatch):
    """waiter 返回 None → 200 + degraded=true + reason=agent_timeout（不 5xx）。pull.ok 表示命令通道成功。"""
    _prepare_machine_and_instance(db_session)
    async def fake_wait(*args, **kwargs): return None
    monkeypatch.setattr(waiter_module.command_waiter, "wait", fake_wait)

    headers = _auth(client)
    resp = client.post(PULL_URL("node-a01", "inst-01"), headers=headers)
    assert resp.status_code == 200
    body = resp.json()["data"]
    assert body["ok"] is True  # 命令下发并等待通道成功执行，这是端点自己的 ok
    assert body["degraded"] is True
    assert body["reason"] == "agent_timeout"
    assert body["command_id"]


def test_pull_machine_not_found_404(client):
    resp = client.post(PULL_URL("nope-machine", "inst-01"), headers=_auth(client))
    assert resp.status_code == 404


def test_pull_permission_operate_required(client, db_session):
    """operate 权限要求——operator 角色应 403。"""
    _prepare_machine_and_instance(db_session)
    # operator 角色
    BasUserRepository(db_session).create("op", hash_password("correct-horse"), "operator")
    tok = client.post("/api/v1/auth/login", json={"username": "op", "password": "correct-horse"}).json()["data"]
    headers = {"Authorization": f"Bearer {tok['accessToken']}"}

    resp = client.post(PULL_URL("node-a01", "inst-01"), headers=headers)
    assert resp.status_code == 403


def test_pull_agent_reports_ok_false_passthrough(client, db_session, monkeypatch):
    """agent 返回 ok=false report → pull 仍然 200，但 result.degraded=true（命令成功执行了，只是 agent 结果里 ok=false）。"""
    _prepare_machine_and_instance(db_session)
    async def fake_wait(*args, **kwargs): return {"ok": False, "pipeline": None, "error": "agent-side failure"}
    monkeypatch.setattr(waiter_module.command_waiter, "wait", fake_wait)

    headers = _auth(client)
    resp = client.post(PULL_URL("node-a01", "inst-01"), headers=headers)
    assert resp.status_code == 200
    body = resp.json()["data"]
    # agent report ok=false → pull.ok 仍然是 True（命令通道成功），但 degraded 反映 report.ok=false
    assert body["ok"] is True
    assert body["degraded"] is True
    assert body["result"]["ok"] is False
