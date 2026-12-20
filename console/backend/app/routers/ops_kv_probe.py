"""W6 KV 探测调试面：历史事件分页/聚合 + 引擎实时 state/config 代理。

鉴权与 ops_turn_latency 完全一致：登录即可读（require_user），不另设权限码。
所有响应走统一信封 `ApiResponse[T]`（`{code,message,data}`）；参数错误沿用
`invalid_parameter` 400 机器码（手工解析，避免 FastAPI 默认 422 信封）。
"""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.exc import OperationalError

from app.core.errors import ApiError
from app.core.security import CurrentUser, require_user
from app.deps import DbSession
from app.schemas.common import ApiResponse
from app.schemas.ops_kv_probe import (
    KVProbeConfigResult,
    KVProbeConfigUpdate,
    OpsKVProbeEventOut,
    OpsKVProbeEventPage,
    OpsKVProbeStats,
)
from app.services import ops_kv_probe_service as service

router = APIRouter(prefix="/api/v1/ops/kv-probe", tags=["ops-kv-probe"])

DEFAULT_PAGE = 1
DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200
MAX_PAGE = 10_000_000
DEFAULT_WINDOW_S = 3600
MAX_WINDOW_S = 30 * 86_400
DEFAULT_STATE_LIMIT = 100
MAX_STATE_LIMIT = 1000


def _parse_int(
    raw: str | None,
    name: str,
    default: int,
    *,
    minimum: int,
    maximum: int,
) -> int:
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ApiError("invalid_parameter", f"{name} must be an integer", 400) from exc
    if value < minimum or value > maximum:
        raise ApiError(
            "invalid_parameter",
            f"{name} must be between {minimum} and {maximum}",
            400,
        )
    return value


def _parse_optional_ts(raw: str | None, name: str):
    if not raw:
        return None
    parsed = service.parse_ts(raw)
    if parsed is None:
        raise ApiError("invalid_parameter", f"{name} must be an ISO 8601 timestamp", 400)
    return parsed


@router.get("/events", response_model=ApiResponse[OpsKVProbeEventPage])
async def list_events(
    db: DbSession,
    session_id: str | None = Query(default=None),
    event_type: str | None = Query(default=None),
    since: str | None = Query(default=None, description="ISO 8601，事件时间下界（含）"),
    until: str | None = Query(default=None, description="ISO 8601，事件时间上界（含）"),
    page: str = Query(default=str(DEFAULT_PAGE)),
    page_size: str = Query(default=str(DEFAULT_PAGE_SIZE)),
    user: CurrentUser = Depends(require_user),
) -> ApiResponse[OpsKVProbeEventPage]:
    page_value = _parse_int(page, "page", DEFAULT_PAGE, minimum=1, maximum=MAX_PAGE)
    page_size_value = _parse_int(
        page_size, "page_size", DEFAULT_PAGE_SIZE, minimum=1, maximum=MAX_PAGE_SIZE
    )
    start = _parse_optional_ts(since, "since")
    end = _parse_optional_ts(until, "until")
    if start is not None and end is not None and start > end:
        raise ApiError("invalid_parameter", "since must not be after until", 400)

    try:
        rows, total = await asyncio.to_thread(
            service.events_page,
            db,
            session_id=session_id,
            event_type=event_type,
            since=start,
            until=end,
            page=page_value,
            page_size=page_size_value,
        )
    except OperationalError as exc:
        # 表由 `alembic upgrade head` 创建；未迁移的库给出 503 而不是 500。
        raise ApiError(
            "kv_probe_unavailable", "ops_kv_probe_event is not migrated", 503
        ) from exc

    page_data = OpsKVProbeEventPage(
        items=[OpsKVProbeEventOut.model_validate(row) for row in rows],
        total=total,
        page=page_value,
        page_size=page_size_value,
    )
    return ApiResponse(data=page_data)


@router.get("/stats", response_model=ApiResponse[OpsKVProbeStats])
async def get_stats(
    db: DbSession,
    session_id: str | None = Query(default=None),
    window_s: str = Query(default=str(DEFAULT_WINDOW_S)),
    user: CurrentUser = Depends(require_user),
) -> ApiResponse[OpsKVProbeStats]:
    window_value = _parse_int(
        window_s, "window_s", DEFAULT_WINDOW_S, minimum=1, maximum=MAX_WINDOW_S
    )
    try:
        data = await asyncio.to_thread(
            service.stats, db, session_id=session_id, window_s=window_value
        )
    except OperationalError as exc:
        raise ApiError(
            "kv_probe_unavailable", "ops_kv_probe_event is not migrated", 503
        ) from exc
    return ApiResponse(data=OpsKVProbeStats(**data))


@router.get("/state", response_model=ApiResponse[dict[str, Any]])
async def get_engine_state(
    session_id: str | None = Query(default=None),
    limit: str = Query(default=str(DEFAULT_STATE_LIMIT)),
    user: CurrentUser = Depends(require_user),
) -> ApiResponse[dict[str, Any]]:
    limit_value = _parse_int(
        limit, "limit", DEFAULT_STATE_LIMIT, minimum=1, maximum=MAX_STATE_LIMIT
    )
    # 降级在 service 内部完成：引擎不可达时这里仍是 200 + engine_reachable=false。
    data = await asyncio.to_thread(
        service.get_engine_state, session_id=session_id, limit=limit_value
    )
    return ApiResponse(data=data)


@router.get("/config", response_model=ApiResponse[dict[str, Any]])
async def get_engine_config(
    user: CurrentUser = Depends(require_user),
) -> ApiResponse[dict[str, Any]]:
    # 不可达/未部署时由 service 抛 ApiError（503/501/502），走统一错误信封。
    data = await asyncio.to_thread(service.get_engine_config)
    return ApiResponse(data=data)


@router.put("/config", response_model=ApiResponse[KVProbeConfigResult])
@router.patch("/config", response_model=ApiResponse[KVProbeConfigResult])
async def update_engine_config(
    body: KVProbeConfigUpdate,
    user: CurrentUser = Depends(require_user),
) -> ApiResponse[KVProbeConfigResult]:
    patch = body.model_dump(exclude_unset=True)
    if not patch:
        raise ApiError(
            "invalid_parameter", "config patch must contain at least one field", 400
        )
    result = await asyncio.to_thread(service.patch_engine_config, patch)
    return ApiResponse(data=KVProbeConfigResult(**result))
