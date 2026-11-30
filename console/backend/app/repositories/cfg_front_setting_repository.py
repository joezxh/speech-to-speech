"""前台设置的读写（行数极小，一次全取）。"""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.cfg_front_setting import CfgFrontSetting


class CfgFrontSettingRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def all(self) -> list[CfgFrontSetting]:
        return list(self.session.scalars(select(CfgFrontSetting)))

    def get(self, config_key: str) -> CfgFrontSetting | None:
        return self.session.scalar(
            select(CfgFrontSetting).where(CfgFrontSetting.config_key == config_key)
        )

    def upsert(self, *, config_key: str, value: str, value_type: str, actor: str) -> CfgFrontSetting:
        row = self.get(config_key)
        if row is None:
            row = CfgFrontSetting(config_key=config_key)
            self.session.add(row)
        row.value = value
        row.value_type = value_type
        row.updated_by = actor
        self.session.commit()
        self.session.refresh(row)
        return row

    def delete(self, config_key: str) -> bool:
        row = self.get(config_key)
        if row is None:
            return False
        self.session.delete(row)
        self.session.commit()
        return True

    def clear(self) -> int:
        result = self.session.execute(delete(CfgFrontSetting))
        self.session.commit()
        return int(result.rowcount or 0)
