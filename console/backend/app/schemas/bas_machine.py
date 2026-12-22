"""machines 路由的请求模型（camelCase 契约，与 machine_service 共用类型）。"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.services.bas_machine_service import (
    BasAutoRegisterIn,
    BasMachineCreate,
    BasMachineUpdate,
    BasRegisterTestIn,
    BasWorkloadIn,
)


class BasWorkloadsPut(BaseModel):
    workloads: list[BasWorkloadIn]


class BasMachineDraftPut(BaseModel):
    """D4：机器草稿保存；base_version 来自 GET draft 的 version（乐观锁）。"""

    patch: dict[str, str]
    base_version: int = 0


class BasMachineDraftRemoveKeys(BaseModel):
    """P0-b：批量删除草稿键（一键移除 refused 键）；base_version 同 PUT 乐观锁。"""

    keys: list[str]
    base_version: int = 0


class BasMachineDeployIn(BaseModel):
    """D6：push/rollback；非 canary 机器的 push 需 confirm_word == machine_id。"""

    mode: str = "push"
    rows: list[str] | None = None
    confirm_word: str = ""


class OpsMachineCommandIn(BaseModel):
    """用户侧下发机器命令。

    serviceId 仅 health_check 使用；payload 供 model_reload 等带参命令透传，
    保持 camelCase 契约（路由层映射为 agent snake_case）。
    """

    kind: str = Field(min_length=1, max_length=32)
    serviceId: str = Field(default="", max_length=64)
    payload: dict = Field(default_factory=dict)


class BasMachineTestIn(BaseModel):
    """机器测试请求：simulate 演练 agent 不来；timeoutMs 限制等待窗口。"""

    simulate: bool = False
    timeoutMs: int = Field(default=15000, ge=1000, le=45000)


__all__ = [
    "OpsMachineCommandIn",
    "BasMachineTestIn",
    "BasAutoRegisterIn",
    "BasMachineCreate",
    "BasMachineDeployIn",
    "BasMachineDraftPut",
    "BasMachineUpdate",
    "BasRegisterTestIn",
    "BasWorkloadsPut",
]
