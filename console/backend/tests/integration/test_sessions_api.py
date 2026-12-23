"""A.9 over HTTP: whitelist in this process, one machine-command hop, one audit row.

The console no longer POSTs to the pipeline directly (2026-11 spec); it issues
a `sessions_update` command to each bound machine and waits for the agent
report. These tests mock that command path so no live pipeline is needed.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import console as console_settings
from app.db.database import get_db
from app.main import create_app
from app.models.bas_instance import BasInstance
from app.models.sess_record import SessRecord
from app.repositories.ops_audit_repository import OpsAuditRepository
from app.repositories.bas_user_repository import BasUserRepository
from app.services import command_waiter, hot_update_service, machine_command_service
from app.services.auth_service import hash_password


@pytest.fixture
def client(db_session, monkeypatch, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))
    monkeypatch.setenv("S2S_INTERNAL_TOKEN", "tok")

    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    BasUserRepository(db_session).create("alice", hash_password("correct-horse"), "admin")
    BasUserRepository(db_session).create("bob", hash_password("correct-horse"), "operator")
    # One bound machine so scope=all / pipeline=0 / session=s1 can reach an agent.
    db_session.add(
        BasInstance(
            instance_id="inst-1",
            base_url="http://127.0.0.1:8765",
            machine_id="m1",
            labels_json={"unit": 0},
        )
    )
    db_session.add(
        SessRecord(
            user_id="alice",
            pipeline_session_id="s1",
            instance_id="inst-1",
            title="test session",
        )
    )
    db_session.commit()
    return TestClient(app)


def _auth(client, username="alice"):
    tokens = client.post(
        "/api/v1/auth/login", json={"username": username, "password": "correct-horse"}
    ).json()["data"]
    return {"Authorization": f"Bearer {tokens['accessToken']}"}


class _CommandRecorder:
    """Stands in for commands + waiter reports; records issued commands."""

    def __init__(self, report=None) -> None:
        self.report = report or {"ok": True, "result": {"updated": [], "failed": []}}
        self.calls: list[dict] = []
        self._seq = 0

    def install(self, monkeypatch) -> None:
        def issue(db, machine_id, kind, *, actor, payload):
            self._seq += 1
            cid = f"cmd-{self._seq}"
            self.calls.append(
                {"machine": machine_id, "kind": kind, "actor": actor, "payload": payload}
            )
            return {"command_id": cid}

        async def wait(command_id, timeout):
            return self.report

        monkeypatch.setattr(machine_command_service, "issue", issue)
        monkeypatch.setattr(command_waiter.command_waiter, "wait", wait)


def test_operator_trim_then_forward_and_audit(client, db_session, monkeypatch):
    recorder = _CommandRecorder(report={"ok": True, "result": {"updated": ["s1"], "failed": []}})
    recorder.install(monkeypatch)
    headers = _auth(client, "bob")

    refused = client.post(
        "/api/v1/sessions/update",
        json={"scope": "session", "target": "s1", "session": {"instructions": "be brief", "model": "x"}},
        headers=headers,
    )
    # A.9: model is a protocol echo; reject it here, before any command hop.
    assert refused.status_code == 400
    assert refused.json()["code"] == "unsupported_field"
    assert refused.json()["detail"] == [{"field": "model"}]
    assert recorder.calls == []

    accepted = client.post(
        "/api/v1/sessions/update",
        json={"scope": "session", "target": "s1", "session": {"instructions": "be brief"}},
        headers=headers,
    )
    assert accepted.status_code == 200
    data = accepted.json()["data"]
    assert data["updated"] == ["s1"]
    assert data["failed"] == []
    assert data["auditId"]
    assert "只影响当前活跃连接" in data["hint"]

    call = recorder.calls[0]
    assert call["machine"] == "m1"
    assert call["kind"] == "sessions_update"
    assert call["payload"] == {"scope": "session", "target": "s1", "session": {"instructions": "be brief"}}

    rows, total = OpsAuditRepository(db_session).list(profile="prod")
    assert total == 1
    row = rows[0]
    assert (row.actor, row.role, row.action, row.result) == ("bob", "operator", "session.update", "ok")
    assert row.fields == ["instructions"]


def test_empty_patch_is_400_invalid_parameter(client, monkeypatch):
    _CommandRecorder().install(monkeypatch)
    response = client.post(
        "/api/v1/sessions/update", json={"scope": "all", "session": {}}, headers=_auth(client)
    )
    assert response.status_code == 400
    assert response.json()["code"] == "invalid_parameter"


def test_scope_pipeline_without_index_is_400(client, monkeypatch):
    _CommandRecorder().install(monkeypatch)
    response = client.post(
        "/api/v1/sessions/update",
        json={"scope": "pipeline", "session": {"instructions": "hi"}},
        headers=_auth(client),
    )
    assert response.status_code == 400
    assert response.json()["code"] == "invalid_parameter"


def test_scope_all_broadcasts_to_the_bound_machine(client, monkeypatch):
    # The command-queue path has no console-side internal-token check; that
    # guard lives in the pipeline introspection endpoints.
    recorder = _CommandRecorder(report={"ok": True, "result": {"updated": [], "failed": []}})
    recorder.install(monkeypatch)
    response = client.post(
        "/api/v1/sessions/update",
        json={"scope": "all", "session": {"instructions": "hi"}},
        headers=_auth(client),
    )
    assert response.status_code == 200
    assert [call["machine"] for call in recorder.calls] == ["m1"]


def test_no_reachable_agent_is_502_agent_unreachable(client, monkeypatch):
    recorder = _CommandRecorder(report={"ok": False, "error": "agent busy"})
    recorder.install(monkeypatch)
    response = client.post(
        "/api/v1/sessions/update",
        json={"scope": "all", "session": {"instructions": "hi"}},
        headers=_auth(client),
    )
    assert response.status_code == 502
    assert response.json()["code"] == "agent_unreachable"
    assert len(recorder.calls) == 1


def test_scope_pipeline_targets_the_unit(client, monkeypatch):
    recorder = _CommandRecorder(report={"ok": True, "result": {"updated": [], "failed": []}})
    recorder.install(monkeypatch)
    response = client.post(
        "/api/v1/sessions/update",
        json={"scope": "pipeline", "target": 0, "session": {"instructions": "hi"}},
        headers=_auth(client),
    )
    assert response.status_code == 200
    assert recorder.calls[0]["payload"]["scope"] == "pipeline"
    assert recorder.calls[0]["payload"]["target"] == 0


def test_scope_session_without_record_is_400(client, monkeypatch):
    recorder = _CommandRecorder()
    recorder.install(monkeypatch)
    response = client.post(
        "/api/v1/sessions/update",
        json={"scope": "session", "target": "unknown", "session": {"instructions": "hi"}},
        headers=_auth(client),
    )
    assert response.status_code == 400
    assert response.json()["code"] == "instance_not_registered"
    assert recorder.calls == []

def test_params_channel_forwards_catalog_keys_and_rejects_unknown(client, monkeypatch):
    """params 通道：catalog hot 键下发；白名单外键 400 拒绝（命令不出栈）。"""
    recorder = _CommandRecorder(
        report={"ok": True, "result": {"updated": ["blocks.vad.settings.thresh"], "failed": []}}
    )
    recorder.install(monkeypatch)
    headers = _auth(client)

    refused = client.post(
        "/api/v1/sessions/update",
        json={"scope": "all", "params": {"runtime.server.port": 8765}},
        headers=headers,
    )
    assert refused.status_code == 400
    assert refused.json()["code"] == "unsupported_field"
    assert refused.json()["detail"] == [{"field": "runtime.server.port"}]
    assert recorder.calls == []

    accepted = client.post(
        "/api/v1/sessions/update",
        json={"scope": "all", "params": {"blocks.vad.settings.thresh": 0.7}},
        headers=headers,
    )
    assert accepted.status_code == 200
    data = accepted.json()["data"]
    assert data["updated"] == ["blocks.vad.settings.thresh"]
    call = recorder.calls[0]
    assert call["kind"] == "sessions_update"
    assert call["payload"]["params"] == {"blocks.vad.settings.thresh": 0.7}
    both = client.post(
        "/api/v1/sessions/update",
        json={
            "scope": "all",
            "session": {"instructions": "hi"},
            "params": {"blocks.vad.settings.thresh": 0.8},
        },
        headers=headers,
    )
    assert both.status_code == 200
    assert recorder.calls[1]["payload"]["session"] == {"instructions": "hi"}
    assert recorder.calls[1]["payload"]["params"] == {"blocks.vad.settings.thresh": 0.8}


def test_params_only_empty_session_patch_is_accepted(client, monkeypatch):
    """只传 params（session 为空 dict）不再报 empty patch。"""
    recorder = _CommandRecorder(report={"ok": True, "result": {"updated": [], "failed": []}})
    recorder.install(monkeypatch)
    response = client.post(
        "/api/v1/sessions/update",
        json={"scope": "all", "session": {}, "params": {"blocks.stt.settings.stt_language": "zh"}},
        headers=_auth(client),
    )
    assert response.status_code == 200
