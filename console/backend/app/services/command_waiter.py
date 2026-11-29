"""进程内命令回执等待器（console 单实例；agent 命令队列回执唤醒）。

等待方是 async 端点，回执入口是同步路由（运行在线程池），因此 resolve
通过 call_soon_threadsafe 投递结果，避免跨线程直接操作 asyncio.Future。
"""

from __future__ import annotations

import asyncio
from typing import Any

Waiter = tuple[asyncio.Future, asyncio.AbstractEventLoop]


class CommandWaiter:
    def __init__(self) -> None:
        self._waiters: dict[str, list[Waiter]] = {}
        self._resolved: dict[str, dict[str, Any]] = {}

    async def wait(self, command_id: str, timeout_s: float) -> dict | None:
        """等待命令回执；超时返回 None（降级，不抛异常）。"""
        if command_id in self._resolved:
            return dict(self._resolved[command_id])
        loop = asyncio.get_running_loop()
        future: asyncio.Future = loop.create_future()
        self._waiters.setdefault(command_id, []).append((future, loop))
        try:
            return await asyncio.wait_for(asyncio.shield(future), timeout_s)
        except TimeoutError:
            return None
        finally:
            entries = self._waiters.get(command_id)
            if entries is not None:
                remaining = [entry for entry in entries if entry[0] is not future]
                if remaining:
                    self._waiters[command_id] = remaining
                else:
                    self._waiters.pop(command_id, None)

    def resolve(self, command_id: str, report: dict) -> None:
        """回执落库后唤醒等待方；重复 resolve 幂等，首个回执胜出。"""
        if command_id in self._resolved:
            return
        payload = dict(report)
        self._resolved[command_id] = payload
        for future, loop in self._waiters.pop(command_id, []):
            if loop.is_closed() or future.done():
                continue
            loop.call_soon_threadsafe(self._set_result, future, dict(payload))

    @staticmethod
    def _set_result(future: asyncio.Future, report: dict) -> None:
        if not future.done():
            future.set_result(report)


command_waiter = CommandWaiter()
