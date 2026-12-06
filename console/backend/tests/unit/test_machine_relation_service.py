"""机器关联聚合服务：缺快照 / 缺实例 / 缺模型时显式置空，不伪造正常（TDD RED → GREEN）。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.models.bas_machine import BasMachine
from app.models.cfg_machine_config import CfgAgentConfigVersion
from app.models.pipe_engine_snapshot import PipeEngineSnapshot
from app.services import cfg_machine_config_service, machine_relation_service as svc
from app.services import pipe_agent_sync_service as sync


@pytest.fixture
def machine(db_session, monkeypatch):
    # 参数期望值依赖 catalog；本用例只验证关联结构与状态，直接给空期望表。
    monkeypatch.setattr(cfg_machine_config_service, "expected_map", lambda db, profile: {})
    db_session.add(
        BasMachine(machine_id="node-z01", addr="10.9.9.9", profile="prod", state="ok")
    )
    db_session.commit()
    return "node-z01"


def test_list_summary_without_snapshot_is_offline(db_session, machine):
    rows = svc.list_relation_summaries(db_session)
    row = next(item for item in rows if item["machineId"] == machine)

    assert row["profile"] == "prod"
    assert row["snapshot"]["state"] == "offline"
    assert row["snapshot"]["reportedAt"] is None
    assert row["snapshot"]["specHash"] == ""
    assert row["pipelineCompare"] == "offline"
    assert row["pipeline"]["name"] == ""
    assert row["models"]["count"] == 0
    assert row["services"]["count"] == 0
    assert row["instances"]["count"] == 0
    assert "snapshot_offline" in {b["key"] for b in row["badges"]}


def test_detail_without_relations_uses_explicit_nulls(db_session, machine):
    detail = svc.build_relation_detail(db_session, machine)

    assert detail["instances"] == []
    assert detail["models"] == []
    assert detail["services"] == []
    assert detail["pipeline"]["pipelineId"] is None
    assert detail["pipeline"]["publishedUnsupported"] is True
    assert detail["snapshot"]["state"] == "offline"
    assert detail["snapshot"]["catalog"]["engineVersion"] == ""
    assert detail["snapshot"]["graph"]["specHash"] == ""
    assert detail["cluster"]["name"] == ""
    assert detail["cluster"]["memberCount"] == 0
    assert detail["params"]["driftCount"] == 0


def test_detail_with_ack_and_fresh_snapshot_compares_match(db_session, machine):
    now = datetime.now(timezone.utc)
    db_session.add(
        PipeEngineSnapshot(
            machine_id=machine,
            pipeline_version="1.0",
            generated_at="",
            digest="deadbeef",
            catalog={"engine_version": "0.9.4", "node_types": [], "backends": []},
            graph={"spec_hash": "a" * 64, "nodes": [], "edges": []},
            engine_info={"capabilities": {"pipelines": []}},
            reported_at=now,
        )
    )
    db_session.add(
        CfgAgentConfigVersion(
            machine_id=machine,
            config_version=1,
            yaml_hash="ack:" + "b" * 64,
            yaml_text="{}",
            rendered_at=now - timedelta(minutes=5),
        )
    )
    db_session.commit()

    detail = svc.build_relation_detail(db_session, machine)
    assert detail["snapshot"]["state"] == "online"
    assert detail["pipeline"]["compare"] == "match"
    assert detail["snapshot"]["catalog"]["engineVersion"] == "0.9.4"
    assert detail["snapshot"]["graph"]["specHash"] == "a" * 64


def test_handle_report_refreshes_reported_at(db_session, machine):
    sync.handle_report(db_session, machine, "catalog", "d1", {})
    row = db_session.query(PipeEngineSnapshot).filter_by(machine_id=machine).one()
    row.reported_at = datetime.now(timezone.utc) - timedelta(hours=1)
    db_session.commit()

    sync.handle_report(db_session, machine, "graph", "d1", {"spec_hash": "s1"})
    reported = row.reported_at
    if reported.tzinfo is None:  # SQLite 回读为 naive datetime
        reported = reported.replace(tzinfo=timezone.utc)
    assert (datetime.now(timezone.utc) - reported).total_seconds() < 5
    assert row.state == "ok"
    assert row.payload_digest == "d1"
