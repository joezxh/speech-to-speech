"""多机模型上报合并：新增/移除/变更/漂移与受管字段保护（TDD RED → GREEN）。"""

from __future__ import annotations

from app.models.bas_cluster import BasCluster
from app.models.bas_machine import BasMachine
from app.models.mdl_registry import MdlCard
from app.services import mdl_registry_sync_service as sync


def test_merge_from_reports_classifies_changes():
    local = {"m1": {"version": "1"}, "m2": {"version": "1"}, "keep": {"version": "1"}}
    reports = [
        {"machine_id": "a", "ok": True, "cards": [
            {"id": "m1", "version": "2"}, {"id": "m3", "version": "1"}
        ]},
        {"machine_id": "b", "ok": True, "cards": [{"id": "m2", "version": "1"}]},
    ]

    result = sync.merge_from_reports("local", local, reports)

    assert result["added"] == ["m3"]
    assert result["removed"] == ["keep"]
    assert result["changed"] == ["m1"]
    assert result["drift"] == []
    assert result["ok_machines"] == ["a", "b"]


def test_merge_from_reports_flags_conflict_and_skips_failed_machine():
    local = {"m1": {"version": "1"}}
    reports = [
        {"machine_id": "a", "ok": True, "cards": [{"id": "m1", "version": "2"}]},
        {"machine_id": "b", "ok": True, "cards": [{"id": "m1", "version": "3"}]},
        {"machine_id": "c", "ok": False, "cards": [{"id": "m1", "version": "9"}]},
    ]

    result = sync.merge_from_reports("local", local, reports)

    assert result["drift"] == [{"model_id": "m1", "versions": ["2", "3"]}]
    assert result["ok_machines"] == ["a", "b"]
    assert "c" not in result["ok_machines"]


def test_handle_agent_cards_preserves_managed_fields(db_session):
    card = MdlCard(
        model_id="m1", name="Old", kind="stt", version="1", provider_id="p",
        weight_format="safetensors", backend_name="stt.demo", status="available",
        managed_status="disabled", managed_notes="do not overwrite",
    )
    db_session.add(card)
    db_session.commit()

    result = sync.handle_agent_cards(
        db_session,
        "node-a01",
        {"cards": [{"id": "m1", "name": "New", "version": "2", "provider": "p", "kind": "stt"}]},
    )

    updated = db_session.query(MdlCard).filter_by(model_id="m1").one()
    assert updated.name == "New"
    assert updated.version == "2"
    assert updated.managed_status == "disabled"
    assert updated.managed_notes == "do not overwrite"
    assert result["upserted"] == ["m1"]


def test_handle_agent_cards_maps_display_name_provider_to_fk(db_session):
    """agent 上报的 provider 是显示名，必须映射到已登记 provider_id 或回退 self。"""
    from app.models.mdl_registry import MdlProvider
    from app.repositories import mdl_provider_repository as provider_repo

    provider_repo.create_provider(
        db_session, provider_id="bailian", name="阿里百炼", type="bailian", source="builtin_seed"
    )

    sync.handle_agent_cards(
        db_session,
        "node-a01",
        {"cards": [
            {"id": "m-bailian", "name": "Bailian model", "kind": "llm", "provider": "阿里百炼"},
            {"id": "m-unknown", "name": "Unknown vendor", "kind": "stt", "provider": "BreezeBlue"},
        ], "backends": []},
    )

    assert db_session.query(MdlCard).filter_by(model_id="m-bailian").one().provider_id == "bailian"
    assert db_session.query(MdlCard).filter_by(model_id="m-unknown").one().provider_id == "self"


def test_sync_all_marks_failed_command_as_degraded(db_session, monkeypatch):
    """命令返回 ok=False 时机器必须计入顶层 degraded，不能报成功。"""
    db_session.add(BasCluster(name="c1"))
    db_session.add(BasMachine(machine_id="node-fail", cluster_id="c1"))
    db_session.commit()

    def fake_issue(db, machine_id, kind, actor=""):
        return {"command_id": "cmd-fail"}

    async def fake_wait(command_id, timeout_s):
        return {"ok": False, "result": {}}

    monkeypatch.setattr(sync.machine_command_service, "issue", fake_issue)
    monkeypatch.setattr(sync.command_waiter.command_waiter, "wait", fake_wait)

    result = sync.sync_all(db_session)

    assert result["degraded"] == ["node-fail"]
    assert result["ok"] is False
    assert result["status"] == "failed"
    assert result["machines"][0]["state"] == "degraded"


def test_sync_all_filters_machines_and_upserts_cards(db_session, monkeypatch):
    db_session.add(BasCluster(name="c1"))
    db_session.add(BasMachine(machine_id="node-a", cluster_id="c1"))
    db_session.add(BasMachine(machine_id="node-b", cluster_id="c1"))
    db_session.commit()

    issued: list[str] = []

    def fake_issue(db, machine_id, kind, actor=""):
        issued.append(machine_id)
        return {"command_id": f"cmd-{machine_id}"}

    async def fake_wait(command_id, timeout_s):
        return {
            "ok": True,
            "result": {
                "cards": [
                    {
                        "id": "m-collected",
                        "name": "From agent",
                        "kind": "stt",
                        "version": "2",
                        "backendName": "stt.demo",
                        "deployment": "local",
                    }
                ],
                "backends": [],
            },
        }

    monkeypatch.setattr(sync.machine_command_service, "issue", fake_issue)
    monkeypatch.setattr(sync.command_waiter.command_waiter, "wait", fake_wait)

    result = sync.sync_all(db_session, machine_ids=["node-b", "ghost"])

    assert issued == ["node-b"]
    assert result["scope"] == "agents"
    assert result["status"] == "partial"
    assert result["degraded"] == ["ghost"]
    assert result["summary"]["removed"] == []
    assert result["summary"]["added"] == ["m-collected"]
    collected = db_session.query(MdlCard).filter_by(model_id="m-collected").one()
    assert collected.source == "agent:node-b"
    assert collected.deployment == "local"


def test_sync_all_accepts_count_only_report_from_real_agent(db_session, monkeypatch):
    """真实 agent 回执只有卡片数量，卡片通过 /ops/agent/model-cards 另行落库。"""
    db_session.add(BasCluster(name="c1"))
    db_session.add(BasMachine(machine_id="node-count", cluster_id="c1"))
    db_session.commit()

    def fake_issue(db, machine_id, kind, actor=""):
        return {"command_id": "cmd-count"}

    async def fake_wait(command_id, timeout_s):
        sync.handle_agent_cards(
            db_session,
            "node-count",
            {"cards": [{"id": "m-count", "name": "From agent", "kind": "stt", "version": "1"}], "backends": []},
        )
        return {"ok": True, "result": {"cards": 1, "backends": 0}}

    monkeypatch.setattr(sync.machine_command_service, "issue", fake_issue)
    monkeypatch.setattr(sync.command_waiter.command_waiter, "wait", fake_wait)

    result = sync.sync_all(db_session)

    assert result["degraded"] == []
    assert result["summary"]["added"] == ["m-count"]
    assert result["summary"]["removed"] == []
    assert result["status"] == "ok"
    assert result["scope"] == "all"
    assert result["total"] == 1
    assert result["changedTotal"] == 1
    assert result["details"][0]["action"] == "added"
    assert result["details"][0]["source"] == "agent:node-count"
    assert result["machines"][0]["state"] == "ok"
    assert result["machines"][0]["cards"] == 1
    assert result["machines"][0]["backends"] == 0
    assert db_session.query(MdlCard).filter_by(model_id="m-count").one().source == "agent:node-count"
    assert sync.handle_agent_cards(db_session, "node-count", {"cards": 3, "backends": 2})["upserted"] == []


def test_sync_all_reports_backend_count_from_receipt(db_session, monkeypatch):
    """回执里的 backends 数量要透传到 machines[].backends。"""
    db_session.add(BasCluster(name="c1"))
    db_session.add(BasMachine(machine_id="node-be", cluster_id="c1"))
    db_session.commit()

    def fake_issue(db, machine_id, kind, actor=""):
        return {"command_id": "cmd-be"}

    async def fake_wait(command_id, timeout_s):
        return {"ok": True, "result": {"cards": 5, "backends": 42}}

    monkeypatch.setattr(sync.machine_command_service, "issue", fake_issue)
    monkeypatch.setattr(sync.command_waiter.command_waiter, "wait", fake_wait)

    result = sync.sync_all(db_session)

    assert result["machines"][0]["backends"] == 42
    assert result["machines"][0]["cards"] == 5


def test_handle_agent_cards_returns_upserted_backend_keys(db_session):
    """handle_agent_cards 要返回落库的后端 key 列表，供上报链路统计。"""
    result = sync.handle_agent_cards(
        db_session,
        "node-a01",
        {
            "cards": [],
            "backends": [
                {"backendKey": "stt.demo", "kind": "stt", "configPrefix": "stt"},
                {"backendKey": "tts.demo", "kind": "tts"},
            ],
        },
    )

    assert result["backends_upserted"] == ["stt.demo", "tts.demo"]
    from app.models.mdl_registry import MdlBackend

    keys = {row.backend_name for row in db_session.query(MdlBackend).all()}
    assert keys == {"stt.demo", "tts.demo"}


def test_handle_agent_deployments_upserts_and_marks_verification(db_session):
    sync.handle_agent_deployments(
        db_session,
        "node-a01",
        {"deployments": [
            {
                "service_id": "svc-1", "machine_id": "node-a01", "kind": "pipeline",
                "engine": "qwen3", "port": 8765, "model_card_id": "m1",
                "startup_params": {"chunk": 4}, "agent_state": "online",
                "verified": True,
            }
        ]},
    )
    sync.handle_agent_deployments(
        db_session,
        "node-a01",
        {"deployments": [
            {
                "service_id": "svc-1", "machine_id": "node-a01", "kind": "pipeline",
                "engine": "qwen3", "port": 8765, "model_card_id": "m1",
                "startup_params": {"chunk": 8}, "agent_state": "degraded",
            }
        ]},
    )

    from app.models.mdl_service import MdlDeployment, MdlService

    assert db_session.query(MdlService).count() == 1
    deployment = db_session.query(MdlDeployment).one()
    assert deployment.startup_params == {"chunk": 8}
    assert deployment.agent_state == "degraded"
    assert deployment.verified_at is not None
