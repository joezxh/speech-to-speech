from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.core.security import CurrentUser, require_user
from app.deps import DbSession
from app.schemas.common import ok
from app.schemas.sess_session import SessUpdateRequest
from app.services import hot_update_service

router = APIRouter(prefix="/api/v1", tags=["sessions"])


@router.post("/sessions/update")
def post_session_update(
    payload: SessUpdateRequest,
    request: Request,
    db: DbSession,
    profile: str = "prod",
    user: CurrentUser = Depends(require_user),
):
    """A.9: chain B. admin and operator alike (A.0.2) — nothing is written to disk."""
    result = hot_update_service.update(
        db,
        profile,
        scope=payload.scope,
        target=payload.target,
        session=payload.session,
        params=payload.params,
        actor=user.username,
        role=user.role,
        request_id=getattr(request.state, "request_id", ""),
    )
    status = int(result.pop("_http_status", 200))
    if status != 200:
        return JSONResponse(status_code=status, content=ok(result))
    return ok(result)
