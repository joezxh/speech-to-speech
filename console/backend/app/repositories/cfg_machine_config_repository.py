"""机器实际生效配置（A3 report 的落点，漂移源；spec 2026-11-17 §7.1）。

每机每键一行（uq_param_machine_config_key），report 逐键 upsert。
密钥类键在进本仓储前已被 agent_config_service.secret_keys_filtered 过滤。
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models.cfg_machine_config import CfgMachineValue


class CfgMachineConfigRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def upsert_report(self, machine_id: str, values: dict) -> int:
        """逐键 upsert；返回落库键数。值统一按字符串存（actual_value 列口径）。"""
        for key, value in values.items():
            row = self.session.scalar(
                select(CfgMachineValue).where(
                    CfgMachineValue.machine_id == machine_id,
                    CfgMachineValue.param_key == key,
                )
            )
            if row is None:
                row = CfgMachineValue(machine_id=machine_id, param_key=key)
                self.session.add(row)
            row.actual_value = str(value)
            row.observed_at = utcnow()
        self.session.commit()
        return len(values)

    def keys_of(self, machine_id: str) -> set[str]:
        """该机器所有已上报 CfgMachineValue 的 param_key 集合。"""
        rows = self.session.scalars(
            select(CfgMachineValue.param_key).where(
                CfgMachineValue.machine_id == machine_id,
            )
        ).all()
        return {str(k) for k in rows}
