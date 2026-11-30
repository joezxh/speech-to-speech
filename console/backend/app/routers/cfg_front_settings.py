"""前台设置读写接口（spec 2026-11-28 §后端 3）。

- `GET  /api/v1/settings/front`：字段目录 + 已存值（未存过的回落默认）。
- `PUT  /api/v1/settings/front`：部分 upsert；值为 null 表示回落默认。
- `POST /api/v1/settings/front/reset`：清空所有行，回到默认值。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.errors import ApiError
from app.core.permissions import require_permission
from app.core.security import CurrentUser
from app.deps import DbSession
from app.schemas.common import ok
from app.schemas.cfg_front_setting import CfgFrontSettingsUpdate
from app.services import cfg_front_setting_service
from app.services.cfg_front_setting_service import FrontSettingError

router = APIRouter(prefix="/api/v1/settings", tags=["settings"])


@router.get("/front")
def get_front(db: DbSession, user: CurrentUser = Depends(require_permission("console:settings:query"))):
    return ok(cfg_front_setting_service.read_front(db))


@router.put("/front")
def put_front(
    payload: CfgFrontSettingsUpdate,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:settings:write")),
):
    try:
        result = cfg_front_setting_service.update_front(db, payload.values, actor=user.username)
    except FrontSettingError as exc:
        raise ApiError("invalid_request", str(exc), 400) from exc
    return ok(result)


@router.post("/front/reset")
def reset_front(
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:settings:write")),
):
    return ok(cfg_front_setting_service.reset_front(db, actor=user.username))
