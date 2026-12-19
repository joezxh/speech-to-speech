"""Compatibility facade for the former `param_draft` table.

Since the 2026-11-29 merge, the flat patch lives in the profile draft row's
``patch`` column; this facade keeps the config-draft call sites
(`cfg_draft_service`, publish flow, voice_service) unchanged while delegating
to `PipeDraftRepository`. 统一管线表迁移后，底层行是 `pipe_pipeline` 的非模板
profile 行（2026-12-01）。
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.pipe_pipeline import CfgPipelineInstance
from app.repositories.pipe_draft_repository import PipeDraftRepository


class CfgDraftRepository:
    def __init__(self, session: Session) -> None:
        self.repo = PipeDraftRepository(session)

    def get(self, profile: str) -> CfgPipelineInstance | None:
        # Return the row even when its patch is empty (callers inspect .patch);
        # `drop()` clears the patch in place rather than deleting the row.
        return self.repo.get(profile)

    def put(self, profile: str, *, base_version: int, patch: dict, actor: str) -> CfgPipelineInstance:
        return self.repo.put_patch(profile, base_version=base_version, patch=patch, actor=actor)

    def drop(self, profile: str) -> bool:
        row = self.repo.get(profile)
        if row is None:
            return False
        # A config-only draft row (no pipeline document) is fully removed;
        # otherwise only its patch is cleared so the v2 draft survives.
        if not row.document:
            return self.repo.drop(profile)
        return self.repo.clear_patch(profile)
