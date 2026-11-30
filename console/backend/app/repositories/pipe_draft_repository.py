from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.pipe_draft import PipeDraft


class PipeDraftRepository:
    """One draft row per profile: full v2 document + flat param patch (R3).

    Both payloads share the same row since the 2026-11-29 schema merge; the
    ``*_patch`` methods are the former `param_draft` table's operations.
    """

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, profile: str) -> PipeDraft | None:
        return self.session.scalar(select(PipeDraft).where(PipeDraft.profile == profile))

    # ── full-document v2 draft ──────────────────────────────────────────
    def create(
        self,
        profile: str,
        *,
        base_version: int,
        schema_version: int,
        document: dict,
        actor: str,
    ) -> PipeDraft:
        row = PipeDraft(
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
    ) -> PipeDraft | None:
        """Atomically bump the draft only when ``expected_revision`` still matches.

        Returns the refreshed row on success, or ``None`` when the stored
        revision has moved on (caller → 409 ``draft_revision_conflict``). The
        conditional ``UPDATE`` makes the read/modify/write race-free even with
        two workers writing the same profile concurrently.
        """
        result = self.session.execute(
            update(PipeDraft)
            .where(PipeDraft.profile == profile, PipeDraft.revision == expected_revision)
            .values(
                base_version=base_version,
                revision=PipeDraft.revision + 1,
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
    def get_patch(self, profile: str) -> PipeDraft | None:
        row = self.get(profile)
        return row if row is not None and row.patch else None

    def put_patch(
        self, profile: str, *, base_version: int, patch: dict, actor: str
    ) -> PipeDraft:
        row = self.get(profile)
        if row is None:
            row = PipeDraft(
                profile=profile,
                base_version=base_version,
                revision=1,
                schema_version=1,
                document={},
                patch=patch,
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
