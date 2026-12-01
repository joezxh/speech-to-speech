from __future__ import annotations

from pydantic import BaseModel, Field


class BasVoiceDuplicateRequest(BaseModel):
    """`POST /voices/{id}/duplicate` — the name is optional, A.18."""

    name: str | None = Field(default=None, max_length=64)


class BasVoiceBindRequest(BaseModel):
    """`POST /voices/{id}/bind` — resolve a voice to a draft patch / session
    voice params (spec §6.3). Pure read: no DB writes, idempotent."""

    backend: str
    target: str = Field(default="draft")  # "draft" | "session"
    cacheDir: str = Field(default="/app/data/voices")
