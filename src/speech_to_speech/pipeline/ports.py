"""PortRegistry: named queues and role lookup for one pipeline unit.

Design §7.1 (pipeline editor console). M0 carries only named queues and
the role registry; splitter taps arrive in M5.

No locking: registration happens single-threaded during assembly, and
``replace_role`` is called serially by the reload coordinator — the same
concurrency model as the existing ``unit.handlers`` in-place replacement.
"""

from __future__ import annotations

from queue import Queue
from typing import Any


class PortRegistry:
    """Named queues plus a role -> handler registry for a PipelineUnit."""

    def __init__(self) -> None:
        self._queues: dict[str, Queue] = {}
        self._roles: dict[str, Any] = {}

    def register_queue(self, name: str, queue: Queue) -> None:
        if name in self._queues:
            raise ValueError(f"Duplicate queue port name: {name!r}.")
        self._queues[name] = queue

    def queue(self, name: str) -> Queue:
        return self._queues[name]

    def register_role(self, role: str, handler: Any) -> None:
        if role in self._roles:
            raise ValueError(f"Duplicate handler role: {role!r}.")
        self._roles[role] = handler

    def handler(self, role: str) -> Any:
        return self._roles[role]

    def roles(self) -> dict[str, Any]:
        return dict(self._roles)

    def replace_role(self, role: str, handler: Any) -> None:
        if role not in self._roles:
            raise KeyError(role)
        self._roles[role] = handler
