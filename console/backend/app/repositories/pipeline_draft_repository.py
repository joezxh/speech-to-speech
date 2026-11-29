from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.pipeline_draft import PipelineDraft


class PipelineDraftRepository:
    """Full-document v2 draft storage with revision-based optimistic locking (R3)."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, profile: str) -> PipelineDraft | None:
        return self.session.scalar(select(PipelineDraft).where(PipelineDraft.profile == profile))

    def create(
        self,
        profile: str,
        *,
        base_version: int,
        schema_version: int,
        document: dict,
        actor: str,
    ) -> PipelineDraft:
        row = PipelineDraft(
            profile=profile,
            base_version=base_version,
            revision=1,
            schema_version=schema_version,
            document=document,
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
    ) -> PipelineDraft | None:
        """Atomically bump the draft only when ``expected_revision`` still matches.

        Returns the refreshed row on success, or ``None`` when the stored
        revision has moved on (caller → 409 ``draft_revision_conflict``). The
        conditional ``UPDATE`` makes the read/modify/write race-free even with
        two workers writing the same profile concurrently.
        """
        result = self.session.execute(
            update(PipelineDraft)
            .where(PipelineDraft.profile == profile, PipelineDraft.revision == expected_revision)
            .values(
                base_version=base_version,
                revision=PipelineDraft.revision + 1,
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

    def drop(self, profile: str) -> bool:
        row = self.get(profile)
        if row is None:
            return False
        self.session.delete(row)
        self.session.commit()
        return True
