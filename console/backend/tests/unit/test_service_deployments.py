"""服务注册页部署快照读接口（2026-11-30 原型对齐）的 service 单测。"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.db.base import Base
from app.services.mdl_deployment_service import overview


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


def test_overview_empty_returns_empty_items_and_none(db_session):
    assert overview(db_session) == {"items": [], "checks": {}, "lastCollectAt": None}


def test_overview_maps_machine_state_and_params(db_session):
    from app.models.bas_machine import BasMachine  # noqa: PLC0415
    from app.models.mdl_service import MdlDeployment  # noqa: PLC0415

    db_session.add(BasMachine(machine_id="node-a01", state="ok"))
    db_session.add(
        MdlDeployment(
            machine_id="node-a01",
            model_card_id="qwen3-tts",
            service_id="pipeline:8765",
            startup_params={"chunk": 4},
            collected_at=datetime(2026, 11, 30, 10, 0, tzinfo=UTC),
            agent_state="online",
        )
    )
    db_session.commit()

    result = overview(db_session)
    assert len(result["items"]) == 1
    item = result["items"][0]
    assert item["machineId"] == "node-a01"
    assert item["modelId"] == "qwen3-tts"
    assert item["serviceId"] == "pipeline:8765"
    assert item["params"] == {"chunk": 4}
    assert item["agentState"] == "online"
    assert item["collectedAt"] is not None


def test_overview_checks_take_latest_command_per_service(db_session):
    from app.models.mdl_service import MdlDeployment, MdlService  # noqa: PLC0415
    from app.models.ops_machine_command import OpsMachineCommand  # noqa: PLC0415

    db_session.add(MdlService(service_id="svc-llm", machine_id="node-a01", kind="llm", port=8040))
    db_session.add(
        MdlDeployment(machine_id="node-a01", model_card_id="qwen3-8b", service_id="llm:8040")
    )
    db_session.add_all(
        [
            OpsMachineCommand(
                command_id="cmd-old", machine_id="node-a01", kind="verify_service",
                payload={"service_id": "llm:8040"}, status="failed", error="old",
                created_at=datetime(2026, 11, 30, 9, 0, tzinfo=UTC),
                finished_at=datetime(2026, 11, 30, 9, 0, tzinfo=UTC),
            ),
            OpsMachineCommand(
                command_id="cmd-new", machine_id="node-a01", kind="verify_service",
                payload={"service_id": "llm:8040"}, status="succeeded", error="",
                created_at=datetime(2026, 11, 30, 10, 0, tzinfo=UTC),
                finished_at=datetime(2026, 11, 30, 10, 0, tzinfo=UTC),
            ),
        ]
    )
    db_session.commit()

    check = overview(db_session)["checks"]["service:svc-llm:node-a01"]
    assert check["ok"] is True
    assert check["status"] == "succeeded"


def test_overview_last_collect_is_max_collected_at(db_session):
    from app.models.mdl_service import MdlDeployment  # noqa: PLC0415

    db_session.add_all(
        [
            MdlDeployment(
                machine_id="node-a01", model_card_id="a", service_id="a:1",
                collected_at=datetime(2026, 11, 30, 8, 0, tzinfo=UTC),
            ),
            MdlDeployment(
                machine_id="node-b02", model_card_id="b", service_id="b:2",
                collected_at=datetime(2026, 11, 30, 11, 0, tzinfo=UTC),
            ),
        ]
    )
    db_session.commit()

    assert overview(db_session)["lastCollectAt"].endswith("2026-11-30T11:00:00")
