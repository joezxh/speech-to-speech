"""机器 pipeline-overview（设计 2026-12-01 §5.4 / 计划 Task 6）。

发布/版本台账已移除：快照对比按「最后一次被 agent 确认（ack）的下发时间」
判定，spec_hash 仅展示；未拿到 ack 或 spec_hash 时一律 unknown。
测试覆盖快照缺失、过期、无可用 spec_hash 与列表端点。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import console as console_settings
from app.db.database import get_db
from app.main import create_app
from app.models.bas_machine import BasMachine
from app.models.pipe_engine_snapshot import PipeEngineSnapshot
from app.models.pipe_pipeline import PipePipeline
from app.repositories.bas_user_repository import BasUserRepository
from app.services.auth_service import hash_password, throttle

DOC = {
    "schema_version": 2,
    "pipelines": {"prod": {"num_pipelines": 1, "stages": {}}},
    "blocks": {"tts-main": {"kind": "tts", "backend": "qwen3"}},
    "nodes": {"vad": {"type": "vad", "backend": "silero", "enabled": True}},
}


@pytest.fixture
def client(db_session, monkeypatch, tmp_path):
    config = tmp_path / "config"
    config.mkdir()
    monkeypatch.setattr(console_settings, "param_config_dir", str(config))
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))

    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    throttle._hits.clear()
    BasUserRepository(db_session).create("alice", hash_password("correct-horse"), "admin")
    return TestClient(app)


def _auth(client, username="alice"):
    tokens = client.post(
        "/api/v1/auth/login", json={"username": username, "password": "correct-horse"}
    ).json()["data"]
    return {"Authorization": f"Bearer {tokens['accessToken']}"}


def _seed(db_session, *, machine_id="node-a01", fresh=True, with_snapshot=True, profile="prod"):
    machine = BasMachine(machine_id=machine_id, addr=f"{machine_id}.lan", profile=profile, state="ok")
    db_session.add(machine)
    template = PipePipeline(
        name=f"tpl-src-{profile}", is_template=True, schema_version=2, revision=1,
        document=DOC, created_by="s", updated_by="s",
    )
    row = PipePipeline(
        name=profile, profile=profile, is_template=False, template_id=None,
        schema_version=2, revision=1, document=DOC, created_by="s", updated_by="s",
    )
    db_session.add_all([template, row])
    db_session.commit()
    row.template_id = template.id
    db_session.commit()
    if with_snapshot:
        db_session.add(
            PipeEngineSnapshot(
                machine_id=machine_id,
                pipeline_version="1.0",
                generated_at="",
                digest="deadbeef" * 4,
                catalog={},
                engine_info={"capabilities": {"models": ["qwen3-tts"]}},
                graph={
                    "schema_version": 2,
                    "nodes": [{"id": "vad", "backend": "silero"}],
                },
                reported_at=(
                    datetime.now(timezone.utc)
                    if fresh
                    else datetime.now(timezone.utc) - timedelta(hours=6)
                ),
            )
        )
    db_session.commit()
    return machine_id


def test_snapshot_compare_unknown_with_fresh_snapshot(client, db_session):
    _seed(db_session)
    data = client.get(
        "/api/v1/machines/node-a01/pipeline-overview", headers=_auth(client)
    ).json()["data"]
    assert data["snapshotCompare"] == "unknown"
    assert data["profile"] == "prod"
    assert data["pipeline"]["pipelineId"] is not None
    assert data["pipeline"]["templateId"] is not None
    assert data["pipeline"]["version"] is None
    assert data["servicesSummary"] == ["silero"]
    # capabilities.models 并不存在（/v1/realtime/capabilities 只回 pipelines[]），
    # 机器未上报 workload 时摘要应为 None，不得拿不存在的字段伪装非空。
    assert data["modelsSummary"] is None
    assert data["lastReportAt"] is not None


def test_offline_when_snapshot_missing(client, db_session):
    _seed(db_session, with_snapshot=False)
    data = client.get(
        "/api/v1/machines/node-a01/pipeline-overview", headers=_auth(client)
    ).json()["data"]
    assert data["snapshotCompare"] == "offline"


def test_offline_when_stale(client, db_session):
    _seed(db_session, fresh=False)
    data = client.get(
        "/api/v1/machines/node-a01/pipeline-overview", headers=_auth(client)
    ).json()["data"]
    # 快照新鲜度是 stale，但没有 ack 下发记录可比 → 比对结论为 unknown，
    # 不得把「快照过期」说成「已确认漂移」或伪装正常。
    assert data["snapshotState"] == "stale"
    assert data["snapshotCompare"] == "unknown"


def test_list_endpoint_covers_all_machines(client, db_session):
    _seed(db_session, machine_id="node-a01")
    _seed(db_session, machine_id="node-b01", profile="canary")
    rows = client.get("/api/v1/machines/pipeline-overview", headers=_auth(client)).json()["data"]
    ids = {r["machineId"] for r in rows}
    assert ids == {"node-a01", "node-b01"}
    by_id = {r["machineId"]: r for r in rows}
    assert by_id["node-a01"]["snapshotCompare"] == "unknown"
    assert by_id["node-b01"]["snapshotCompare"] == "unknown"
    assert by_id["node-a01"]["lastCommand"] is None
