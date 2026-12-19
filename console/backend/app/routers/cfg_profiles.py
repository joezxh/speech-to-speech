from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from app.core.errors import ApiError
from app.core.exposure import validate_profile_name
from app.core.security import CurrentUser, require_user
from app.deps import DbSession
from app.repositories.ops_audit_repository import OpsAuditRepository
from app.schemas.common import iso_utc, ok
from app.services import cfg_draft_service

router = APIRouter(prefix="/api/v1", tags=["drafts"])


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "")


@router.get("/profiles/{profile}/draft")
def get_draft(profile: str, db: DbSession, user: CurrentUser = Depends(require_user)):
    """A.2: a patch, not a document; secrets come back as `***`."""
    return ok(cfg_draft_service.read_draft(db, validate_profile_name(profile)))


@router.delete("/profiles/{profile}/draft")
def delete_draft(profile: str, request: Request, db: DbSession, user: CurrentUser = Depends(require_user)):
    """A.4: destructive, so admin only."""
    name = validate_profile_name(profile)
    if user.role != "admin":
        raise ApiError("forbidden", "only an admin may discard a draft", 403)
    return ok(
        cfg_draft_service.discard_draft(db, name, actor=user.username, role=user.role, request_id=_request_id(request))
    )


@router.get("/profiles/{profile}/audit")
def get_audit(
    profile: str,
    db: DbSession,
    actor: str = "",
    action: str = "",
    result: str = "",
    field: str = "",
    from_: str | None = Query(None, alias="from"),
    to: str | None = None,
    page: int = Query(1, ge=1),
    pageSize: int = Query(50, ge=1, le=200),
    user: CurrentUser = Depends(require_user),
):
    """A.8: field names, never values (§10.1)."""
    # 审计日志是历史记录，不依赖 cfg_profile_doc 基底文档是否已导入；
    # 与全局 /api/v1/audit 保持一致，只校验 profile 名格式，不因未播种而 404。
    name = validate_profile_name(profile)
    rows, total = OpsAuditRepository(db).list(
        profile=name, actor=actor, action=action, result=result, field=field,
        since=_since(from_), until=_since(to), page=page, page_size=pageSize,
    )
    return ok({
        "list": [
            {
                "auditId": str(row.id),
                "at": iso_utc(row.at),
                "actor": row.actor,
                "role": row.role,
                "action": row.action,
                "fields": list(row.fields or []),
                "result": row.result,
                "errorCode": row.error_code,
                "durationS": row.duration_s,
                "requestId": row.request_id,
            }
            for row in rows
        ],
        "total": total,
        "page": page,
        "pageSize": pageSize,
    })


def _since(value: str | None):
    from datetime import datetime

    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ApiError("invalid_parameter", f"not an ISO 8601 time: {value!r}", 400) from exc
