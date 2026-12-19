from __future__ import annotations


from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.pipe_pipeline import CfgPipelineInstance


class PipeDraftRepository:
    """One draft row per profile: full v2 document + flat param patch (R3).

    统一管线表迁移（设计 2026-12-01 §5.3）：草稿行改存 ``pipe_pipeline`` 的
    非模板 profile 行（每 profile 一行，机器直接关联的管线都不是模板）；
    ``pipe_draft`` 表已在 0055 中删除。本类方法面与原 pipe_draft 仓储一致，
    上游（pipe_document_service / publish_flow_service / cfg_draft_service
    经 ``CfgDraftRepository`` facade / voice 适配层）无感。
    """

    def __init__(self, session: Session) -> None:
        self.session = session

    def _row(self, profile: str) -> CfgPipelineInstance | None:
        return self.session.scalar(
            select(CfgPipelineInstance).where(
                CfgPipelineInstance.profile == profile,
                CfgPipelineInstance.is_template.is_(False),
            )
        )

    # 统一管线表下 get 的别名语义不变：返回该 profile 的非模板行。
    def get(self, profile: str) -> CfgPipelineInstance | None:
        return self._row(profile)

    # ── full-document v2 draft ──────────────────────────────────────────
    def create(
        self,
        profile: str,
        *,
        base_version: int,
        schema_version: int,
        document: dict,
        actor: str,
    ) -> CfgPipelineInstance:
        row = CfgPipelineInstance(
            name=profile,
            profile=profile,
            is_template=False,
            base_version=base_version,
            revision=1,
            schema_version=schema_version,
            document=document,
            created_by=actor,
            updated_by=actor,
        )
        self.session.add(row)
        self.session.commit()
        self.session.refresh(row)
        return row

    def update_if_revision(
        self,
        profile: str,
        expected_revision: int,
        *,
        base_version: int,
        schema_version: int,
        document: dict,
        actor: str,
    ) -> CfgPipelineInstance | None:
        """Atomically bump the draft only when ``expected_revision`` still matches.

        Returns the refreshed row on success, or ``None`` when the stored
        revision has moved on (caller → 409 ``draft_revision_conflict``). The
        conditional ``UPDATE`` makes the read/modify/write race-free even with
        two workers writing the same profile concurrently.
        """
        result = self.session.execute(
            update(CfgPipelineInstance)
            .where(
                CfgPipelineInstance.profile == profile,
                CfgPipelineInstance.is_template.is_(False),
                CfgPipelineInstance.revision == expected_revision,
            )
            .values(
                base_version=base_version,
                revision=CfgPipelineInstance.revision + 1,
                schema_version=schema_version,
                document=document,
                updated_by=actor,
            )
        )
        if result.rowcount == 0:
            self.session.rollback()
            return None
        self.session.commit()
        return self.get(profile)

    # ── flat param patch (merged from `param_draft`) ────────────────────
    def get_patch(self, profile: str) -> CfgPipelineInstance | None:
        row = self.get(profile)
        return row if row is not None and row.patch else None

    def put_patch(
        self, profile: str, *, base_version: int, patch: dict, actor: str
    ) -> CfgPipelineInstance:
        row = self.get(profile)
        if row is None:
            row = CfgPipelineInstance(
                name=profile,
                profile=profile,
                is_template=False,
                base_version=base_version,
                revision=1,
                schema_version=1,
                document={},
                patch=patch,
                created_by=actor,
                updated_by=actor,
            )
            self.session.add(row)
        else:
            row.base_version = base_version
            row.patch = patch
            row.updated_by = actor
        self.session.commit()
        self.session.refresh(row)
        return row

    def clear_patch(self, profile: str) -> bool:
        row = self.get(profile)
        if row is None or not row.patch:
            return False
        row.patch = {}
        self.session.commit()
        return True

    def drop(self, profile: str) -> bool:
        row = self.get(profile)
        if row is None:
            return False
        self.session.delete(row)
        self.session.commit()
        return True
