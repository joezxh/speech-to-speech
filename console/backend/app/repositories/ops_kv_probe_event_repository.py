from __future__ import annotations

import math
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.ops_kv_probe_event import OpsKVProbeEvent

# 分位数只在过滤窗口内最多取这么多非空 probe_ms 行在 Python 侧计算，
# 避免在高频事件表上做全量排序（计划 W6 明确的简单可靠方案）。
MAX_STATS_ROWS = 10_000


def add_many(session: Session, rows: list[dict[str, Any]]) -> int:
    """批量插入（只追加，不做 upsert：每个 KV_PROBE 行都是独立事件）。"""
    if not rows:
        return 0
    session.add_all([OpsKVProbeEvent(**row) for row in rows])
    session.commit()
    return len(rows)


def _conditions(
    *,
    session_id: str | None = None,
    event_type: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> list[Any]:
    conditions: list[Any] = []
    if session_id:
        conditions.append(OpsKVProbeEvent.session_id == session_id)
    if event_type:
        conditions.append(OpsKVProbeEvent.event_type == event_type)
    if since is not None:
        conditions.append(OpsKVProbeEvent.ts >= since)
    if until is not None:
        conditions.append(OpsKVProbeEvent.ts <= until)
    return conditions


def list_events(
    session: Session,
    *,
    session_id: str | None = None,
    event_type: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    page: int = 1,
    page_size: int = 50,
) -> tuple[list[OpsKVProbeEvent], int]:
    """分页查询，按事件时间倒序（同时间按 id 倒序），返回 (rows, total)。"""
    conditions = _conditions(
        session_id=session_id, event_type=event_type, since=since, until=until
    )
    total = int(
        session.scalar(
            select(func.count()).select_from(OpsKVProbeEvent).where(*conditions)
        )
        or 0
    )
    statement = (
        select(OpsKVProbeEvent)
        .where(*conditions)
        .order_by(OpsKVProbeEvent.ts.desc(), OpsKVProbeEvent.id.desc())
        .offset(max(0, page - 1) * page_size)
        .limit(page_size)
    )
    return list(session.scalars(statement).all()), total


def percentile(values: list[float], p: float) -> float | None:
    """Nearest-rank：不做插值，答案始终来自真实测量值（与 turn-latency 同口径）。"""
    if not values:
        return None
    ordered = sorted(values)
    index = max(1, math.ceil(p * len(ordered))) - 1
    return float(ordered[index])


def session_stats(
    session: Session,
    *,
    session_id: str | None = None,
    event_type: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> dict[str, Any]:
    """窗口聚合：事件总数、按 event_type 计数、probe_ms 的 avg/p50/p95。

    计数与分组下推 SQL；分位数取窗口内最近（查询无显式排序，按主键扫描）
    至多 MAX_STATS_ROWS 个非空样本在 Python 侧计算，样本数一并返回，
    调用方可以据此判断聚合是否被截断。
    """
    conditions = _conditions(
        session_id=session_id, event_type=event_type, since=since, until=until
    )
    event_count = int(
        session.scalar(
            select(func.count()).select_from(OpsKVProbeEvent).where(*conditions)
        )
        or 0
    )

    grouped = session.execute(
        select(OpsKVProbeEvent.event_type, func.count())
        .where(*conditions)
        .group_by(OpsKVProbeEvent.event_type)
    ).all()
    by_type = {str(name): int(count) for name, count in grouped}

    probe_values = [
        float(value)
        for value in session.scalars(
            select(OpsKVProbeEvent.probe_ms)
            .where(*conditions, OpsKVProbeEvent.probe_ms.is_not(None))
            .limit(MAX_STATS_ROWS)
        ).all()
        if value is not None
    ]
    avg_ms = round(sum(probe_values) / len(probe_values), 3) if probe_values else None
    return {
        "event_count": event_count,
        "by_type": by_type,
        "probe_samples": len(probe_values),
        "probe_avg_ms": avg_ms,
        "probe_p50_ms": percentile(probe_values, 0.50),
        "probe_p95_ms": percentile(probe_values, 0.95),
    }


def latest_event_ts(session: Session, *, session_id: str | None = None) -> datetime | None:
    """最新事件时间，供 indexer/面板判断观测新鲜度。"""
    statement = select(func.max(OpsKVProbeEvent.ts))
    if session_id:
        statement = statement.where(OpsKVProbeEvent.session_id == session_id)
    return session.scalar(statement)
