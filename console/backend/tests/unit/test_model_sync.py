"""多机模型上报合并：新增/移除/变更/漂移与受管字段保护（TDD RED → GREEN）。"""

from __future__ import annotations

from app.models.model_registry import ParamModelCard
from app.services import model_registry_sync_service as sync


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
    card = ParamModelCard(
        model_id="m1", name="Old", kind="stt", version="1", provider="p",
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

    updated = db_session.query(ParamModelCard).filter_by(model_id="m1").one()
    assert updated.name == "New"
    assert updated.version == "2"
    assert updated.managed_status == "disabled"
    assert updated.managed_notes == "do not overwrite"
    assert result["upserted"] == ["m1"]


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

    from app.models.service_registry import ParamModelDeployment, ParamServiceRegistry

    assert db_session.query(ParamServiceRegistry).count() == 1
    deployment = db_session.query(ParamModelDeployment).one()
    assert deployment.startup_params == {"chunk": 8}
    assert deployment.agent_state == "degraded"
    assert deployment.verified_at is not None
