"""W6 KV probe 观测服务：历史查询/聚合 + 引擎 internal API 受控代理。

代理约定（与 pipe_validate_service 同一套 base_url / S2S_INTERNAL_TOKEN /
错误信封）：

* `GET /internal/kv-probe/state` 是实时面板的增强数据，引擎不可达时**不抛
  500**，返回结构化降级 `{enabled: False, engine_reachable: False, ...}`；
* `GET /internal/kv-probe/config` 是配置抽屉的数据源，不可达时抛 ApiError，
  由全局异常处理器产出与其他代理一致的 `{code,message,...}` 错误信封
  （503 kv_probe_engine_unreachable；404 → 501 kv_probe_endpoint_missing）；
* `PATCH/PUT /config` 失败不抛 5xx，返回 `{applied: [], failed: [{field:"*",
  reason:"engine_unreachable: ..."}]}`，前端按字段级失败渲染。
"""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.config import console as console_settings
from app.core.errors import ApiError
from app.repositories import ops_kv_probe_event_repository as repo
from app.schemas.common import iso_utc

STATE_TIMEOUT_S = 3.0
CONFIG_GET_TIMEOUT_S = 5.0
CONFIG_PATCH_TIMEOUT_S = 10.0

DEFAULT_WINDOW_S = 3600

_UNREACHABLE_CODE = "kv_probe_engine_unreachable"


# ---------------------------------------------------------------------------
# 历史查询（DB）
# ---------------------------------------------------------------------------


def parse_ts(value: str | None) -> datetime | None:
    text = (value or "").strip()
    if not text:
        return None
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text.replace(",", "."))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def events_page(
    session: Session,
    *,
    session_id: str | None = None,
    event_type: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    page: int = 1,
    page_size: int = 50,
) -> tuple[list[Any], int]:
    return repo.list_events(
        session,
        session_id=session_id,
        event_type=event_type,
        since=since,
        until=until,
        page=page,
        page_size=page_size,
    )


def stats(
    session: Session,
    *,
    session_id: str | None = None,
    window_s: int = DEFAULT_WINDOW_S,
    now: datetime | None = None,
) -> dict[str, Any]:
    end = now or datetime.now(UTC)
    start = end - timedelta(seconds=window_s)
    data = repo.session_stats(
        session, session_id=session_id, since=start, until=end
    )
    latest = repo.latest_event_ts(session, session_id=session_id)
    data["window_s"] = window_s
    data["session_id"] = session_id
    data["latest_event_ts"] = iso_utc(latest)
    return data


# ---------------------------------------------------------------------------
# 引擎代理（HTTP）
# ---------------------------------------------------------------------------


def _engine_request(
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    timeout: float,
) -> Any:
    token = str(console_settings.s2s_internal_token or os.environ.get("S2S_INTERNAL_TOKEN", "")).strip()
    if not token:
        raise ApiError(
            "internal_token_missing",
            "S2S_INTERNAL_TOKEN is not configured for the console",
            503,
        )
    base = (console_settings.pipeline_base_url or "").strip().rstrip("/")
    if not base:
        raise ApiError(
            "pipeline_base_url_missing",
            "PIPELINE_BASE_URL is not configured",
            503,
        )
    try:
        response = httpx.request(
            method,
            f"{base}{path}",
            params=params,
            json=json_body,
            headers={"Authorization": f"Bearer {token}"},
            timeout=timeout,
        )
    except httpx.HTTPError as exc:
        raise ApiError(
            _UNREACHABLE_CODE,
            f"engine request {method} {path} failed: {type(exc).__name__}: {exc}",
            503,
        ) from exc

    if response.status_code in (401, 403):
        raise ApiError(
            "kv_probe_engine_token_rejected",
            "the pipeline rejected the internal token; check S2S_INTERNAL_TOKEN",
            502,
        )
    if response.status_code == 404:
        raise ApiError(
            "kv_probe_endpoint_missing",
            f"the pipeline has no {path} endpoint (engine W3 not deployed?)",
            501,
        )
    if response.status_code >= 400:
        detail = ""
        try:
            body = response.json()
            if isinstance(body, dict):
                detail = str(body.get("message") or body.get("error") or body)[:300]
            else:
                detail = str(body)[:300]
        except ValueError:
            detail = response.text[:300]
        raise ApiError(
            "kv_probe_engine_error",
            f"engine returned HTTP {response.status_code}: {detail}",
            502,
        )
    try:
        return response.json()
    except ValueError as exc:
        raise ApiError(
            "kv_probe_bad_response",
            "engine returned a non-JSON response",
            502,
        ) from exc


def get_engine_state(
    *, session_id: str | None = None, limit: int = 100
) -> dict[str, Any]:
    """实时 ring 快照代理；任何引擎侧不可用都退化为空态而不是 500。"""
    params: dict[str, Any] = {"limit": int(limit)}
    if session_id:
        params["session_id"] = session_id
    try:
        body = _engine_request(
            "GET",
            "/internal/kv-probe/state",
            params=params,
            timeout=STATE_TIMEOUT_S,
        )
    except ApiError as exc:
        return {
            "enabled": False,
            "engine_reachable": False,
            "events": [],
            "stats": None,
            "reason": f"{exc.code}: {exc.message}",
        }
    if not isinstance(body, dict):
        body = {"events": body if isinstance(body, list) else []}
    body.setdefault("enabled", True)
    body["engine_reachable"] = True
    body.setdefault("events", [])
    body.setdefault("stats", None)
    return body


def get_engine_config() -> dict[str, Any]:
    body = _engine_request(
        "GET", "/internal/kv-probe/config", timeout=CONFIG_GET_TIMEOUT_S
    )
    if not isinstance(body, dict):
        return {"raw": body}
    return body


def patch_engine_config(patch: dict[str, Any]) -> dict[str, Any]:
    """热更新代理；传输/引擎失败转成字段级 failed 结构（HTTP 仍为 200）。"""
    try:
        body = _engine_request(
            "PATCH",
            "/internal/kv-probe/config",
            json_body=patch,
            timeout=CONFIG_PATCH_TIMEOUT_S,
        )
    except ApiError as exc:
        return {
            "applied": [],
            "failed": [
                {"field": "*", "reason": f"engine_unreachable: {exc.message}"}
            ],
            "engine_reachable": False,
        }

    if isinstance(body, dict):
        applied = body.get("applied")
        failed = body.get("failed")
        if isinstance(applied, list) or isinstance(failed, list):
            return {
                "applied": applied if isinstance(applied, list) else [],
                "failed": failed if isinstance(failed, list) else [],
                "engine_reachable": True,
            }
        # 引擎直接回显整份配置（没有 applied/failed 聚合）：认为提交的键均已接受。
        return {
            "applied": sorted(str(key) for key in patch),
            "failed": [],
            "engine_reachable": True,
            "config": body,
        }
    return {
        "applied": sorted(str(key) for key in patch),
        "failed": [],
        "engine_reachable": True,
        "config": {"raw": body},
    }