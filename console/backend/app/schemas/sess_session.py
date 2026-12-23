from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class SessUpdateRequest(BaseModel):
    """A.9's body. `scope`/`target` are validated in the service, not here.

    A `Literal` here would raise `RequestValidationError` and hand FastAPI's
    default 422 body back to the client, which has no `code` field — the console
    frontend translates codes, never freeform text (Global Constraints).
    """

    scope: str = "all"
    target: int | str | None = None
    session: dict[str, Any] = Field(default_factory=dict)
    # 参数级热更（catalog 键 → 值，如 blocks.vad.settings.thresh）：与 session
    # 二选一或同传。白名单 = param_effect_keys.HOT_PARAM_KEYS（生成物）。
    params: dict[str, Any] | None = None
