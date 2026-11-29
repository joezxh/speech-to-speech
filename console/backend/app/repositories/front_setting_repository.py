"""前台设置的读写（行数极小，一次全取）。"""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.front_setting import ParamFrontSetting


class FrontSettingRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def all(self) -> list[ParamFrontSetting]:
        return list(self.session.scalars(select(ParamFrontSetting)))

    def get(self, config_key: str) -> ParamFrontSetting | None:
        return self.session.scalar(
            select(ParamFrontSetting).where(ParamFrontSetting.config_key == config_key)
        )

    def upsert(self, *, config_key: str, value: str, value_type: str, actor: str) -> ParamFrontSetting:
        row = self.get(config_key)
        if row is None:
            row = ParamFrontSetting(config_key=config_key)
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
        result = self.session.execute(delete(ParamFrontSetting))
        self.session.commit()
        return int(result.rowcount or 0)
