"""配置项读写（spec 2026-11-17 §2.1）。

播种语义在这里：**只写缺失的键**，已存在的键不覆盖——这是"env 仅首次播种、
之后以表为准"的落点（设计 §4.5）。运维写的值不该被一次重启冲掉。
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.cfg_config import CfgConfig


class CfgConfigRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_all(self) -> list[CfgConfig]:
        return list(self.session.scalars(select(CfgConfig).order_by(CfgConfig.config_key)))

    def values(self) -> dict[str, str]:
        """库里的全部键值（只有真正写进表里的键）。"""
        return {row.config_key: row.value for row in self.list_all()}

    def get(self, key: str) -> CfgConfig | None:
        return self.session.scalar(select(CfgConfig).where(CfgConfig.config_key == key))

    def upsert(
        self,
        *,
        key: str,
        value: str,
        description: str,
        restart_required: bool,
        updated_by: str,
    ) -> CfgConfig:
        """写一个键（运维写入用）：已存在则更新。"""
        row = self.get(key)
        if row is None:
            row = CfgConfig(
                config_key=key,
                value=value,
                description=description,
                restart_required=restart_required,
                updated_by=updated_by,
            )
            self.session.add(row)
            self.session.commit()
            self.session.refresh(row)
            return row
        row.value = value
        row.description = description
        row.restart_required = restart_required
        row.updated_by = updated_by
        self.session.commit()
        self.session.refresh(row)
        return row

    def insert_missing(self, rows: Sequence[tuple[str, str, str, bool]]) -> list[str]:
        """播种：只插缺失的键，返回真正写入的键列表。

        rows 每项是 (key, value, description, restart_required)；类型与分组来自目录。
        """
        existing = set(self.values())
        written: list[str] = []
        for key, value, description, restart_required in rows:
            if key in existing:
                continue
            self.session.add(
                CfgConfig(
                    config_key=key,
                    value=value,
                    description=description,
                    restart_required=restart_required,
                    updated_by="seed",
                )
            )
            existing.add(key)
            written.append(key)
        if written:
            self.session.commit()
        return written
