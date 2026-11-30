"""命令回执等待器：回执唤醒、超时降级、重复回执幂等（TDD RED → GREEN）。"""

from __future__ import annotations

import asyncio

from app.services.command_waiter import CommandWaiter


async def test_wait_returns_report_when_resolved():
    waiter = CommandWaiter()
    report = {"ok": True, "result": {"catalog": {"nodes": []}}}

    waiting = asyncio.create_task(waiter.wait("cmd-1", 1.0))
    await asyncio.sleep(0)
    waiter.resolve("cmd-1", report)

    assert await waiting == report


async def test_wait_returns_none_on_timeout():
    waiter = CommandWaiter()

    assert await waiter.wait("cmd-missing", 0.01) is None


async def test_resolve_is_idempotent_and_late_wait_sees_first_report():
    waiter = CommandWaiter()
    first = {"ok": True, "result": {"seq": 1}}
    second = {"ok": False, "error": "late report must not overwrite"}

    waiter.resolve("cmd-2", first)
    waiter.resolve("cmd-2", second)

    assert await waiter.wait("cmd-2", 0.01) == first


async def test_all_waiters_receive_first_report_once():
    waiter = CommandWaiter()
    report = {"ok": True, "result": {"verified": True}}

    waiters = [asyncio.create_task(waiter.wait("cmd-3", 1.0)) for _ in range(3)]
    await asyncio.sleep(0)
    waiter.resolve("cmd-3", report)
    waiter.resolve("cmd-3", {"ok": False, "error": "duplicate"})

    assert await asyncio.gather(*waiters) == [report, report, report]


async def test_agent_report_route_wakes_command_waiter(monkeypatch):
    from app.routers import ops_agent as agent_router
    from app.schemas.ops_agent import OpsAgentCommandReportIn
    from app.services import command_waiter as waiter_module

    command_id = "cmd-route"
    waiting = asyncio.create_task(waiter_module.command_waiter.wait(command_id, 1.0))
    await asyncio.sleep(0)
    monkeypatch.setattr(agent_router.ops_agent_registry_service, "authenticate", lambda db, auth: "m-01")
    monkeypatch.setattr(
        agent_router.machine_command_service,
        "report",
        lambda *args, **kwargs: {"command_id": command_id, "status": "succeeded"},
    )

    response = agent_router.report_command(
        command_id,
        OpsAgentCommandReportIn(ok=True, result={"seq": 7}),
        None,
        "Bearer token",
    )

    assert response["data"]["status"] == "succeeded"
    assert await waiting == {
        "ok": True,
        "result": {"seq": 7},
        "error": "",
        "status": "succeeded",
    }
