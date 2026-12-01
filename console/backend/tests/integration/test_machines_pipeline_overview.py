"""机器 pipeline-overview（设计 2026-12-01 §5.4 / 计划 Task 6）。

四态参数化：match/drift/offline/unknown + 模板名回填 + 列表端点。
对比键是 cfg_version.spec_hash ↔ 快照 graph.spec_hash（同形 64 位）。
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone

import pytest
import yaml
from fastapi.testclient import TestClient

from app.config import console as console_settings
from app.db.database import get_db
from app.main import create_app
from app.models.bas_machine import BasMachine
from app.models.cfg_version import CfgVersion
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
YAML_TEXT = "schema_version: 2\npipelines:\n  prod:\n    num_pipelines: 1\n"


def _engine_spec_hash(text: str) -> str:
    canonical = json.dumps(
        yaml.safe_load(text) or {},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


MATCH_HASH = _engine_spec_hash(YAML_TEXT)
DRIFT_HASH = "f" * 64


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


def _seed(db_session, *, machine_id="node-a01", graph_spec_hash=MATCH_HASH, fresh=True, with_snapshot=True, profile="prod"):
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
    db_session.add(
        CfgVersion(
            profile=profile, version=1, status="live",
            yaml_text=YAML_TEXT, yaml_sha256="0" * 64, env_sha256="0" * 64,
            source_pipeline_id=row.id, source_template_id=template.id,
            spec_hash=MATCH_HASH,
        )
    )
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
                    "spec_hash": graph_spec_hash,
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


@pytest.mark.parametrize(
    ("graph_spec_hash", "expected"),
    [
        pytest.param(MATCH_HASH, "match", id="match"),
        pytest.param(DRIFT_HASH, "drift", id="drift"),
    ],
)
def test_snapshot_compare_match_and_drift(client, db_session, graph_spec_hash, expected):
    _seed(db_session, graph_spec_hash=graph_spec_hash)
    data = client.get(
        "/api/v1/machines/node-a01/pipeline-overview", headers=_auth(client)
    ).json()["data"]
    assert data["snapshotCompare"] == expected
    assert data["profile"] == "prod"
    assert data["pipeline"]["templateName"] == "tpl-src-prod"
    assert data["pipeline"]["source"] == "template"
    assert data["pipeline"]["pipelineId"] is not None
    assert data["servicesSummary"] == ["silero"]
    assert data["modelsSummary"] == ["qwen3-tts"]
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
    assert data["snapshotCompare"] == "offline"


def test_unknown_when_graph_has_no_usable_spec_hash(client, db_session):
    _seed(db_session)
    snap = db_session.query(PipeEngineSnapshot).one()
    snap.graph = {"schema_version": 2, "spec_hash": "deadbeef"}
    db_session.commit()
    data = client.get(
        "/api/v1/machines/node-a01/pipeline-overview", headers=_auth(client)
    ).json()["data"]
    assert data["snapshotCompare"] == "unknown"


def test_list_endpoint_covers_all_machines(client, db_session):
    _seed(db_session, machine_id="node-a01")
    _seed(db_session, machine_id="node-b01", graph_spec_hash=DRIFT_HASH, profile="canary")
    rows = client.get("/api/v1/machines/pipeline-overview", headers=_auth(client)).json()["data"]
    ids = {r["machineId"] for r in rows}
    assert ids == {"node-a01", "node-b01"}
    by_id = {r["machineId"]: r for r in rows}
    assert by_id["node-a01"]["snapshotCompare"] == "match"
    assert by_id["node-b01"]["snapshotCompare"] == "drift"
    assert by_id["node-a01"]["lastCommand"] is None
