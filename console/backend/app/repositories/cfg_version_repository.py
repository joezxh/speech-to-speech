from __future__ import annotations

from hashlib import sha256

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.cfg_version import CfgVersion


def _sha(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


class CfgVersionRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def next_number(self, profile: str) -> int:
        current = self.session.scalar(select(func.max(CfgVersion.version)).where(CfgVersion.profile == profile))
        return int(current or 0) + 1

    def create(
        self,
        profile: str,
        *,
        status: str,
        yaml_text: str,
        env_sha256: str,
        note: str,
        author: str,
        source_pipeline_id: int | None = None,
        source_template_id: int | None = None,
        spec_hash: str | None = None,
    ) -> CfgVersion:
        row = CfgVersion(
            profile=profile,
            version=self.next_number(profile),
            status=status,
            note=note[:500],
            author=author,
            yaml_text=yaml_text,
            yaml_sha256=_sha(yaml_text),
            env_sha256=env_sha256,
            # 统一管线表溯源（设计 2026-12-01 §5.3/§5.6）：spec_hash 与引擎
            # introspection 同算法（canonical-JSON sha256），供机器快照 drift 对比。
            source_pipeline_id=source_pipeline_id,
            source_template_id=source_template_id,
            spec_hash=spec_hash,
        )
        self.session.add(row)
        self.session.commit()
        self.session.refresh(row)
        return row

    def set_status(
        self,
        row: CfgVersion,
        status: str,
        *,
        error_code: str | None = None,
        duration_s: float | None = None,
        rolled_back_to: int | None = None,
    ) -> CfgVersion:
        row.status = status
        row.error_code = error_code
        row.duration_s = duration_s
        row.rolled_back_to = rolled_back_to
        self.session.commit()
        self.session.refresh(row)
        return row

    def get(self, profile: str, version: int) -> CfgVersion | None:
        return self.session.scalar(
            select(CfgVersion).where(CfgVersion.profile == profile, CfgVersion.version == version)
        )

    def latest_live(self, profile: str, *, exclude: int | None = None) -> CfgVersion | None:
        stmt = select(CfgVersion).where(CfgVersion.profile == profile, CfgVersion.status == "live")
        if exclude is not None:
            stmt = stmt.where(CfgVersion.version != exclude)
        return self.session.scalar(stmt.order_by(CfgVersion.version.desc()).limit(1))

    def list(self, profile: str, *, page: int = 1, page_size: int = 20) -> tuple[list[CfgVersion], int]:
        base = select(CfgVersion).where(CfgVersion.profile == profile)
        total = self.session.scalar(select(func.count()).select_from(base.subquery())) or 0
        rows = self.session.scalars(
            base.order_by(CfgVersion.version.desc()).offset((page - 1) * page_size).limit(page_size)
        ).all()
        return list(rows), int(total)

    def dangling(self) -> list[CfgVersion]:
        return list(self.session.scalars(select(CfgVersion).where(CfgVersion.status == "publishing")).all())
