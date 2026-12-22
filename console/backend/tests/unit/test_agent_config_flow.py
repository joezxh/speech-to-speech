"""Task 6（2026-11-17 原型对齐计划）——agent 配置面 A2/A3/A4。

- A2 GET /api/v1/agent/config：If-None-Match 命中当前 etag → 304；
- A3 POST /api/v1/agent/config/report：values 逐键 upsert 进 param_machine_config，
  drift_count 与 profile live 期望值比对；密钥类键不落库；
- A4 POST /api/v1/agent/config/ack：ok=false 的版本不留快照（从环形中剔除）。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.config import console as console_settings
from app.db.base import Base
from app.db.database import get_db
from app.main import create_app
from app.models.cfg_machine_config import CfgAgentConfigVersion, CfgMachineDraft, CfgMachineValue
from app.repositories.bas_user_repository import BasUserRepository
from app.schemas.ops_agent import OpsAgentRegisterIn, HeartbeatIn
from app.services import ops_agent_registry_service as svc
from app.services.auth_service import hash_password
from app.services.bas_machine_service import BasMachineCreate

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "parameter-catalog.min.yaml"

PROFILE_YAML = """\
schema_version: 1
runtime:
  log_level: info
blocks:
  vad-main: {kind: vad, backend: silero, settings: {min_silence_ms: 700}}
"""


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


@pytest.fixture
def client(db_session, monkeypatch, tmp_path, seed_catalog, seed_profile):
    directory = tmp_path / "config"
    directory.mkdir()
    (directory / "prod.yaml").write_text(PROFILE_YAML, encoding="utf-8")
    # 目录与配置档基底都只认数据库：盘上文件只是播种材料。
    seed_catalog(FIXTURE)
    seed_profile("prod", directory / "prod.yaml")

    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))

    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)


@pytest.fixture
def token(db_session) -> str:
    """建档 → 注册 → 首次心跳，返回可用 machine token。"""
    machine_service_create(db_session)
    code = _register_code
    registered = svc.register(
        db_session,
        OpsAgentRegisterIn(
            register_code=code,
            machine={"machine_id": "node-a01"},
            workloads=[{"kind": "pipeline", "port": 8765}],
        ),
    )
    svc.heartbeat(
        db_session,
        "node-a01",
        HeartbeatIn(protocol_version=1, machine={"machine_id": "node-a01"}),
    )
    return registered["machine_token"]


_register_code = ""


def machine_service_create(db_session) -> None:
    from app.services import bas_machine_service

    global _register_code
    _, _register_code = bas_machine_service.create_bas_machine(
        db_session, BasMachineCreate(machineId="node-a01", addr="10.12.0.31"), actor="alice"
    )


def _pull(client, token: str, headers: dict | None = None):
    return client.get(
        "/api/v1/agent/config",
        params={"machine_id": "node-a01"},
        headers={"Authorization": f"Bearer {token}", **(headers or {})},
    )


def test_pull_returns_yaml_version_and_etag(client, token):
    response = _pull(client, token)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["config_version"] == 1
    assert data["etag"]
    assert "min_silence_ms: 700" in data["yaml_text"]
    assert data["rendered_at"]


def test_pull_with_matching_if_none_match_returns_304(client, token):
    first = _pull(client, token).json()["data"]
    again = _pull(client, token, headers={"If-None-Match": first["etag"]})
    assert again.status_code == 304

    changed = _pull(client, token, headers={"If-None-Match": 'W/"cfg-deadbeef0000"'})
    assert changed.status_code == 200


def test_pull_with_mismatched_machine_id_is_forbidden(client, token):
    response = client.get(
        "/api/v1/agent/config",
        params={"machine_id": "node-other"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


def test_report_upserts_values_and_counts_drift(client, token, db_session):
    response = client.post(
        "/api/v1/agent/config/report",
        json={
            "config_version": 1,
            "applied_at": "2026-11-17T10:00:00Z",
            "values": {"vad.min_silence_ms": "900", "llm.api_key": "sk-x"},
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["accepted"] is True
    assert data["drift_count"] == 1, "live 期望 700，上报 900 记 1 漂移；密钥键不下库"

    rows = db_session.scalars(
        select(CfgMachineValue).where(CfgMachineValue.machine_id == "node-a01")
    ).all()
    assert len(rows) == 1, "密钥键被过滤，不落库"
    assert rows[0].param_key == "vad.min_silence_ms"
    assert rows[0].actual_value == "900"
    assert rows[0].observed_at is not None

    # 二次上报同键 → upsert 而非新行；回到期望值 → drift 0
    second = client.post(
        "/api/v1/agent/config/report",
        json={
            "config_version": 1,
            "applied_at": "2026-11-17T10:01:00Z",
            "values": {"vad.min_silence_ms": "700"},
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert second.json()["data"]["drift_count"] == 0
    assert (
        len(
            db_session.scalars(
                select(CfgMachineValue).where(CfgMachineValue.machine_id == "node-a01")
            ).all()
        )
        == 1
    )
    assert (
        db_session.scalar(
            select(CfgMachineValue).where(CfgMachineValue.machine_id == "node-a01")
        ).actual_value
        == "700"
    )


def test_ack_success_keeps_snapshot_and_failure_drops_it(client, token, db_session):
    data = _pull(client, token).json()["data"]

    ack_ok = client.post(
        "/api/v1/agent/config/ack",
        json={"config_version": data["config_version"], "ok": True, "error": None},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ack_ok.status_code == 200
    snapshots = db_session.scalars(
        select(CfgAgentConfigVersion).where(CfgAgentConfigVersion.machine_id == "node-a01")
    ).all()
    assert [s.config_version for s in snapshots] == [1]
    assert snapshots[0].yaml_text == data["yaml_text"]

    # 再拉一版 → v2；ack 失败 → 该版本不留快照
    _pull(client, token)
    ack_fail = client.post(
        "/api/v1/agent/config/ack",
        json={"config_version": 2, "ok": False, "error": "supervisor restart failed"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ack_fail.status_code == 200
    versions = [
        s.config_version
        for s in db_session.scalars(
            select(CfgAgentConfigVersion).where(CfgAgentConfigVersion.machine_id == "node-a01")
        ).all()
    ]
    assert versions == [1], "ack 失败的版本从快照环形中剔除"


def test_ack_ring_keeps_at_most_five_versions(client, token, db_session):
    for _ in range(7):
        _pull(client, token)
    versions = sorted(
        s.config_version
        for s in db_session.scalars(
            select(CfgAgentConfigVersion).where(CfgAgentConfigVersion.machine_id == "node-a01")
        ).all()
    )
    assert versions == [3, 4, 5, 6, 7], "按机保留最近 5 版"


def test_ack_writes_full_69_char_marker_without_truncation(client, token, db_session):
    """回归：yaml_hash 列曾为 varchar(64)，ack 打 "ack:" 前缀（4 + 64 = 68 字符）触发
    StringDataRightTruncation → agent 的 config/ack 永久 500（40.30 部署实测，
    迁移 0016 已扩到 80）。"""
    data = _pull(client, token).json()["data"]
    response = client.post(
        "/api/v1/agent/config/ack",
        json={"config_version": data["config_version"], "ok": True, "error": None},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    row = db_session.scalar(
        select(CfgAgentConfigVersion).where(CfgAgentConfigVersion.machine_id == "node-a01")
    )
    assert row is not None
    assert row.yaml_hash.startswith("ack:")
    assert len(row.yaml_hash) == 68, "ack 前缀标记必须完整落库（4 + 64 位摘要）"
    assert len(row.yaml_hash.removeprefix("ack:")) == 64


def _seed_refused_draft(db_session) -> None:
    """最小 profile 只有 vad 块，llm.* 草稿键无落点 → refused（复现 pipeline-1 现场）。"""
    db_session.add(CfgMachineDraft(machine_id="node-a01", param_key="llm.model_name", value="qwen-x"))
    db_session.commit()


def _admin_headers(client, db_session) -> dict:
    BasUserRepository(db_session).create("alice", hash_password("correct-horse"), "admin")
    access = client.post(
        "/api/v1/auth/login", json={"username": "alice", "password": "correct-horse"}
    ).json()["data"]["accessToken"]
    return {"Authorization": f"Bearer {access}"}


def test_strict_pull_still_400_but_partial_pull_returns_200_with_refused(client, token, db_session):
    """P0-b：默认严格语义不变；?partial=true 跳过 refused 并回传清单。"""
    _seed_refused_draft(db_session)

    strict = _pull(client, token)
    assert strict.status_code == 400
    assert "llm.model_name" in strict.text

    partial = client.get(
        "/api/v1/agent/config",
        params={"machine_id": "node-a01", "partial": "true"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert partial.status_code == 200
    data = partial.json()["data"]
    assert data["refused"][0]["key"] == "llm.model_name"
    assert data["refused"][0]["reason"]
    assert any("llm.model_name" in warning for warning in data["warnings"])
    assert "min_silence_ms: 700" in data["yaml_text"]

    # partial 落快照后，相同 etag 的 partial 拉取走 304
    not_modified = client.get(
        "/api/v1/agent/config",
        params={"machine_id": "node-a01", "partial": "true"},
        headers={"Authorization": f"Bearer {token}", "If-None-Match": data["etag"]},
    )
    assert not_modified.status_code == 304


def test_draft_render_check_and_remove_keys_endpoints(client, token, db_session):
    """P0-b：预检端点返回 refused；一键删键端点清掉后预检转绿。"""
    _seed_refused_draft(db_session)
    headers = _admin_headers(client, db_session)

    check = client.get(
        "/api/v1/machines/node-a01/draft/render-check", headers=headers
    )
    assert check.status_code == 200
    body = check.json()["data"]
    assert body["valid"] is False
    assert [item["key"] for item in body["refused"]] == ["llm.model_name"]
    assert body["refused"][0]["reason"]

    draft = client.get("/api/v1/machines/node-a01/draft", headers=headers).json()["data"]
    assert draft["version"] == 1

    removed = client.post(
        "/api/v1/machines/node-a01/draft/remove-keys",
        headers=headers,
        json={"keys": ["llm.model_name"], "base_version": draft["version"]},
    )
    assert removed.status_code == 200
    removed_body = removed.json()["data"]
    assert removed_body["removed"] == ["llm.model_name"]
    assert removed_body["version"] == 0

    recheck = client.get(
        "/api/v1/machines/node-a01/draft/render-check", headers=headers
    )
    assert recheck.status_code == 200
    assert recheck.json()["data"]["valid"] is True

    # 过期 base_version → 409
    conflict = client.post(
        "/api/v1/machines/node-a01/draft/remove-keys",
        headers=headers,
        json={"keys": ["llm.model_name"], "base_version": 99},
    )
    assert conflict.status_code == 409
