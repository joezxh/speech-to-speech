"""POST /machines/{id}/agent-sync 与 GET latest 集成测试。"""
from __future__ import annotations

from app.models.bas_machine import BasMachine
from app.repositories.bas_machine_repository import BasMachineRepository
from app.repositories.bas_user_repository import BasUserRepository
from app.services.auth_service import hash_password
from app.services import deploy_agent_sync_service as svc

SYNC_URL = lambda m: f"/api/v1/machines/{m}/agent-sync"
LATEST_URL = lambda m: f"/api/v1/machines/{m}/agent-sync/latest"
PROGRESS_URL = lambda m: f"/api/v1/machines/{m}/agent-sync/progress"


def _auth(client, username="alice"):
    tok = client.post(
        "/api/v1/auth/login", json={"username": username, "password": "correct-horse"}
    ).json()["data"]
    return {"Authorization": f"Bearer {tok['accessToken']}"}


def _seed_machine(db_session, machine_id="node-a01"):
    BasMachineRepository(db_session).create(
        row=BasMachine(
            machine_id=machine_id,
            cluster_id="c01",
            state="running",
            registry_mode="manual",
            platform="gpu",
        )
    )
    db_session.commit()


def _ok_fakes():
    return (
        lambda db, mid, t: ({}, None),
        lambda db, mid, t: ({"degraded": [], "summary": {"added": [], "changed": [], "drift": []}}, None),
        lambda db, mid, t: ({}, None),
    )


def test_agent_sync_success_returns_run(client, db_session, monkeypatch):
    _seed_machine(db_session)
    pi, ms, md = _ok_fakes()
    monkeypatch.setattr(svc, "_pull_pipeline_inspect", pi)
    monkeypatch.setattr(svc, "_pull_model_sync", ms)
    monkeypatch.setattr(svc, "_pull_machine_diagnose", md)

    resp = client.post(SYNC_URL("node-a01"), headers=_auth(client))
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["machineId"] == "node-a01"
    assert data["id"]
    assert "associations" in data


def test_agent_sync_degraded_still_200(client, db_session, monkeypatch):
    _seed_machine(db_session)
    monkeypatch.setattr(svc, "_pull_pipeline_inspect", lambda db, mid, t: (None, "agent_timeout"))
    monkeypatch.setattr(svc, "_pull_model_sync", lambda db, mid, t: (None, "agent_timeout"))
    monkeypatch.setattr(svc, "_pull_machine_diagnose", lambda db, mid, t: (None, "agent_timeout"))

    resp = client.post(SYNC_URL("node-a01"), headers=_auth(client))
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["status"] == "failed"
    assert data["degraded"]["machineDiagnose"] == "agent_timeout"


def test_agent_sync_machine_not_found_404(client, db_session):
    _seed_machine(db_session)
    resp = client.post(SYNC_URL("nope"), headers=_auth(client))
    assert resp.status_code == 404


def test_agent_sync_requires_operate_permission(client, db_session):
    _seed_machine(db_session)
    BasUserRepository(db_session).create("op", hash_password("correct-horse"), "operator")
    tok = client.post("/api/v1/auth/login", json={"username": "op", "password": "correct-horse"}).json()["data"]
    headers = {"Authorization": f"Bearer {tok['accessToken']}"}

    resp = client.post(SYNC_URL("node-a01"), headers=headers)
    assert resp.status_code == 403


def test_get_latest_returns_run_or_null(client, db_session, monkeypatch):
    _seed_machine(db_session)
    # 没有记录 → data null
    resp = client.get(LATEST_URL("node-a01"), headers=_auth(client))
    assert resp.status_code == 200
    assert resp.json()["data"] is None

    # 执行一次同步 → 能查到
    pi, ms, md = _ok_fakes()
    monkeypatch.setattr(svc, "_pull_pipeline_inspect", pi)
    monkeypatch.setattr(svc, "_pull_model_sync", ms)
    monkeypatch.setattr(svc, "_pull_machine_diagnose", md)
    run = client.post(SYNC_URL("node-a01"), headers=_auth(client)).json()["data"]

    latest = client.get(LATEST_URL("node-a01"), headers=_auth(client)).json()["data"]
    assert latest is not None and latest["id"] == run["id"]


def test_get_latest_machine_not_found_404(client, db_session):
    _seed_machine(db_session)
    resp = client.get(LATEST_URL("nope"), headers=_auth(client))
    assert resp.status_code == 404


def test_agent_sync_progress_lifecycle(client, db_session, monkeypatch):
    """进度端点：未采集为 null；成功采集后 done + runId + 四阶段条目。"""
    svc._PROGRESS.clear()
    _seed_machine(db_session, "node-p01")
    headers = _auth(client)

    resp = client.get(PROGRESS_URL("node-p01"), headers=headers)
    assert resp.status_code == 200
    assert resp.json()["data"] is None

    pi, ms, md = _ok_fakes()
    monkeypatch.setattr(svc, "_pull_pipeline_inspect", pi)
    monkeypatch.setattr(svc, "_pull_model_sync", ms)
    monkeypatch.setattr(svc, "_pull_machine_diagnose", md)
    run = client.post(SYNC_URL("node-p01"), headers=headers).json()["data"]

    prog = client.get(PROGRESS_URL("node-p01"), headers=headers).json()["data"]
    assert prog["status"] == "done"
    assert prog["percent"] == 100
    assert prog["runId"] == run["id"]
    assert [item["stage"] for item in prog["items"]] == [
        "pipeline_inspect",
        "model_sync",
        "machine_diagnose",
        "persist",
    ]
    assert all(item["ok"] for item in prog["items"])


def test_agent_sync_progress_degraded_marks_stage_failed(client, db_session, monkeypatch):
    """阶段失败不中断：stages 如实标记 failed，成功阶段条目保留。"""
    svc._PROGRESS.clear()
    _seed_machine(db_session, "node-p02")
    monkeypatch.setattr(svc, "_pull_pipeline_inspect", lambda db, mid, t: (None, "agent_timeout"))
    monkeypatch.setattr(
        svc,
        "_pull_model_sync",
        lambda db, mid, t: ({"degraded": [], "summary": {"added": [], "changed": []}}, None),
    )
    monkeypatch.setattr(svc, "_pull_machine_diagnose", lambda db, mid, t: ({}, None))

    client.post(SYNC_URL("node-p02"), headers=_auth(client))
    prog = client.get(PROGRESS_URL("node-p02"), headers=_auth(client)).json()["data"]
    assert prog["stages"]["pipeline_inspect"] == "failed"
    assert prog["stages"]["model_sync"] == "done"
    # 整体 failed（三路里两路成功、一路失败 → run.status=partial → 流程 done）
    assert prog["status"] == "done"
    stages_in_items = [item["stage"] for item in prog["items"]]
    assert "pipeline_inspect" not in stages_in_items
    assert "model_sync" in stages_in_items


def test_agent_sync_progress_machine_not_found_404(client, db_session):
    _seed_machine(db_session)
    resp = client.get(PROGRESS_URL("nope"), headers=_auth(client))
    assert resp.status_code == 404
