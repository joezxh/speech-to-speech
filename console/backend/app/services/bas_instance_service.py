"""A.10: one read-only aggregate so the instance page calls one endpoint (B1).

P1.3 (spec §11): once the registry has rows the aggregate switches to the
monitor's cached view and gains ``summary``/``instances``; with an empty
registry the legacy direct-read path runs verbatim, so every pre-registry
field and monkeypatch seam keeps working unchanged.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlparse

from app.config import allocator, console
from app.repositories.ops_instance_metric_repository import OpsInstanceMetricRepository
from app.repositories.bas_instance_repository import BasInstanceRepository
from app.services import ops_allocator as allocator_service
from app.services import ops_instance_monitor, pool, process_probe

# spec §4.4：窗口分母为 0 → null，绝不 0（需求确认点 4）。
ERROR_RATE_WINDOW_S = 300


def host_of(base_url: str) -> str:
    """机器身份 = base_url 的 host（不含端口，spec §2.2）。解析失败退回原串。"""
    try:
        return urlparse(base_url).hostname or base_url
    except ValueError:
        return base_url


def derive_machine_counts(rows: list, status_lookup) -> tuple[int, int]:
    """(machines_total, machines_online)：host 去重；在线 = 该 host 至少有一个 online 实例。
    /clusters 聚合与本文件 summary 共用，防口径漂移（spec §4.2）。"""
    hosts = {host_of(row.base_url) for row in rows}
    online_hosts = {
        host_of(row.base_url)
        for row in rows
        if (state := status_lookup(row.instance_id)) is not None and state.status == "online"
    }
    return len(hosts), len(online_hosts)


def _probe_error_key(last_error: str) -> str:
    """把巡检异常文本收敛成稳定短 key，保持告警三段式（spec §11）。"""
    text = last_error.lower()
    if "getaddrinfo" in text or "name resolution" in text or "dns" in text:
        return "dns_failed"
    if "connecterror" in text or "connection refused" in text or "connectionerror" in text:
        return "connect_failed"
    if "timeout" in text or "timed out" in text:
        return "probe_timeout"
    return "probe_failed"


def _alloc_window(db, cluster: str | None) -> list[dict]:
    since = datetime.now(UTC) - timedelta(seconds=ERROR_RATE_WINDOW_S)
    return OpsInstanceMetricRepository(db).alloc_window_by_cluster(cluster, since=since)


def _error_fields(db, cluster: str | None, *, per_instance: list[dict] | None = None) -> dict:
    per_instance = _alloc_window(db, cluster) if per_instance is None else per_instance
    ok_total = sum(r["ok"] for r in per_instance)
    fail_503 = sum(r["fail_503"] for r in per_instance)
    fail_none = sum(r["fail_none"] for r in per_instance)
    # 一次分配尝试恰好落入三类计数器之一（allocator 每次只 bump 其一）——两类失败不重复计数。
    denominator = ok_total + fail_503 + fail_none
    rate = None if denominator == 0 else round((fail_503 + fail_none) / denominator, 4)
    failures = [(r["instance_id"], r["fail_503"] + r["fail_none"]) for r in per_instance]
    # 并列取 instance_id 字典序最小（确定性）：先按 -失败数、再按 id 升序。
    top = min((t for t in failures if t[1] > 0), key=lambda t: (-t[1], t[0]), default=None)
    return {"error_rate_5m": rate, "top_error_instance": top[0] if top else None}


def collect(profile: str, version: int | None, *, db, cluster: str | None = None) -> dict[str, Any]:
    rows = BasInstanceRepository(db).list_all()
    if rows and cluster is not None:
        # 缺省 = 全部行（现状不变）；给定 = 过滤 cluster_id（spec §4.4）。
        rows = [row for row in rows if row.cluster_id == cluster]
    if rows:
        return _collect_registry(profile, version, rows, db=db, cluster=cluster)
    return _collect_legacy(profile, version)


def _container_block(info: process_probe.ProcessInfo) -> dict[str, Any]:
    # Still called `container`: one container, one pipeline process inside it.
    # startedAt/image come from the image label when the deploy sets it;
    # the console cannot ask docker (no socket, §10.1).
    return {
        "name": info.name,
        "status": "running" if info.running else (info.state or "unknown"),
        "startedAt": None,
        "image": os.environ.get("S2S_IMAGE", "").strip(),
        "pid": info.pid,
        "detail": info.detail,
    }


def _collect_legacy(profile: str, version: int | None) -> dict[str, Any]:
    state = pool.read_pool()
    usage = pool.read_usage() if state.reachable else None
    info = process_probe.get_probe().state(console.supervisor_program)

    alerts: list[str] = []
    if not state.reachable:
        alerts.append("pool_unreachable")
    if state.stuck:
        alerts.append("pool_stuck")
    if info.confirmed_stopped():
        alerts.append("pipeline_stopped")
    if state.reachable and usage is None:
        alerts.append("usage_unavailable")

    return {
        "profile": profile,
        "version": version,
        "container": _container_block(info),
        "pool": None
        if not state.reachable
        else {
            "size": state.size,
            "inUse": state.in_use,
            "units": [
                {
                    "index": unit.get("index"),
                    "state": unit.get("state"),
                    "sessionId": unit.get("session_id"),
                }
                for unit in state.units
            ],
        },
        "usage": usage,
        "alerts": alerts,
    }


def _collect_registry(
    profile: str, version: int | None, rows: list[Any], *, db, cluster: str | None
) -> dict[str, Any]:
    view = ops_instance_monitor.snapshot()
    local_key = next(
        (
            r.instance_id
            for r in rows
            if r.base_url.rstrip("/") == console.pipeline_base_url.rstrip("/")
        ),
        "",
    )
    local = view.get(local_key)
    info = process_probe.get_probe().state(console.supervisor_program)
    alerts: list[str] = []
    instances: list[dict[str, Any]] = []
    # 5m 分配窗口一次查询，同时喂 error_rate 汇总与每实例 rpm（拓扑 chip 真源）。
    metric_rows = _alloc_window(db, cluster)
    rpm_by_id = {
        r["instance_id"]: round((r["ok"] + r["fail_503"] + r["fail_none"]) / ERROR_RATE_WINDOW_S * 60, 1)
        for r in metric_rows
    }
    for row in rows:
        state = view.get(row.instance_id)
        reachable = state is not None and state.pool is not None
        if not reachable:
            # state 存在但 pool=None 是"已探测、探测失败"，不是"没观测到"；
            # 后者只在注册表里完全没有该实例（或从未探测过）时才成立。
            if state is None:
                error = "not_observed"
            elif state.pool is not None:
                error = state.pool.error
            else:
                error = _probe_error_key(state.last_error) if state.last_error else "not_observed"
            alerts.append(f"pool_unreachable:{row.instance_id}:{error}")
        elif state.pool.stuck:
            alerts.append(f"pool_stuck:{row.instance_id}")
        if row.max_sessions_hint and reachable and state.pool.size != row.max_sessions_hint:
            alerts.append(f"instance_capacity_mismatch:{row.instance_id}")  # spec §6.2
        instances.append(
            {
                "instance_id": row.instance_id,
                "base_url": row.base_url,
                "machine_id": row.machine_id,  # spec 2026-11-17 §7.1：空 = 未绑定实例
                "status": state.status if state else "unknown",
                "weight": row.weight,
                "enabled": row.enabled,
                "drain_requested": row.drain_requested,
                "size": state.pool.size if reachable else None,
                "in_use": state.pool.in_use if reachable else None,
                "free": state.effective_free if reachable else None,
                "stuck": state.pool.stuck if reachable else None,
                "probe_ms": state.probe_ms if state else None,
                "p95_probe_ms": state.p95_probe_ms if state else None,
                # 每分钟分配尝试数（5m 窗口，ok+503+no_instance）：无样本 = null，绝不 0。
                "rpm_5m": rpm_by_id.get(row.instance_id),
                # 能力指纹（spec §5.1）：派生状态，只驻留内存。空数组 = 还没探测过。
                "capabilities": sorted(state.capabilities) if state else [],
                "capability_issues": dict(state.capability_issues) if state else {},
                "units": [
                    {"index": u.get("index"), "state": u.get("state"), "sessionId": u.get("session_id")}
                    for u in (state.pool.units if reachable else ())
                ],
                "last_error": state.last_error if state else "",
                "observed_by": allocator.resolved_console_id,
                "declared_mismatch": bool(row.max_sessions_hint)
                and reachable
                and state.pool.size != row.max_sessions_hint,
            }
        )
    if info.confirmed_stopped():
        alerts.append("pipeline_stopped")
    summary = {
        "instances_total": len(instances),
        "online": sum(1 for i in instances if i["status"] == "online"),
        "offline": sum(1 for i in instances if i["status"] == "offline"),
        "degraded": sum(1 for i in instances if i["status"] == "degraded"),
        "draining": sum(1 for i in instances if i["status"] == "draining"),
        "slots_total": sum(i["size"] or 0 for i in instances),
        "slots_in_use": sum(i["in_use"] or 0 for i in instances),
        "slots_free": sum(i["free"] or 0 for i in instances),
        # P1.4 已交付：本机已签发未领取的 grant 数（spec §10）。
        "pending_grants": allocator_service.pending_count(),
    }
    machines_total, machines_online = derive_machine_counts(rows, view.get)
    summary.update({"machines_total": machines_total, "machines_online": machines_online})
    summary.update(_error_fields(db, cluster, per_instance=metric_rows))
    legacy_pool = local.pool if local is not None and local.pool else None
    return {
        "profile": profile,
        "version": version,
        "container": _container_block(info),
        "pool": None
        if legacy_pool is None
        else {
            "size": legacy_pool.size,
            "inUse": legacy_pool.in_use,
            "units": [
                {
                    "index": u.get("index"),
                    "state": u.get("state"),
                    "sessionId": u.get("session_id"),
                }
                for u in legacy_pool.units
            ],
        },
        "usage": local.usage if local else None,
        "alerts": alerts,
        "summary": summary,
        "instances": instances,
    }
