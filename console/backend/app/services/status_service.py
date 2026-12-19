"""A.11: what the console needs before it renders anything at all."""

from __future__ import annotations

import os
from typing import Any

from sqlalchemy import text

from app.config import _schema, allocator, auth, console
from app.config import store as config_store
from app.repositories.bas_instance_repository import BasInstanceRepository
from app.services import catalog_service, ops_instance_monitor, pool, process_probe, validator_service


def _db_ok(db) -> bool:
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return False
    return True


def _pipeline_ok(info, reachable: bool) -> bool:
    """The top bar's one word. `running` comes from supervisor, which only exists
    inside the deployment container; on a dev box (`RESTART_MODE=noop`) the probe
    answers `unknown`, and then `/v1/pool` is the honest witness: if it answers,
    the pipeline is serving the exact endpoint the voice link dials.
    """
    if not reachable:
        return False
    return info.running or info.state == "unknown"


def _catalog_state() -> tuple[str, str]:
    """(generated_from, error)。

    参数目录已是 fail-closed（未播种抛 CatalogNotSeeded），但状态页的契约是
    「永远 200 + 事实」：这里如实报告未播种，而不是让整个 /status 500。启动与
    参数接口仍然 fail-closed。
    """
    try:
        return catalog_service.load().generated_from, ""
    except catalog_service.CatalogError as exc:
        return "", str(exc)


def _registry_state() -> tuple[bool, str]:
    """(登记表是否可用, error)；未播种时 _schema 抛 SchemaNotSeeded。"""
    try:
        return _schema.catalog_ok(), ""
    except _schema.SchemaError as exc:
        return False, str(exc)


def _config_source_summary() -> str:
    """配置来源概览；登记表不可用时 `source_summary()` 会抛，如实降级为 unavailable。"""
    try:
        return config_store.source_summary()
    except _schema.SchemaError:
        return "unavailable"


def snapshot(db, profile: str) -> dict[str, Any]:
    """Never raises for a downstream failure: A.11 wants a 200 with the facts."""
    db_ok = _db_ok(db)
    info = process_probe.get_probe().state(console.supervisor_program)
    reachable = pool.read_pool().reachable
    # P1.3 (spec §12): allocator/seed state, guarded so a dead DB still yields a 200.
    instances_registered = len(BasInstanceRepository(db).list_all()) if db_ok else 0
    secrets_consistent = all(
        (
            auth.jwt_secret_key,
            os.environ.get("USAGE_HASH_SECRET", ""),
            os.environ.get("S2S_ADMIN_TOKEN", ""),
            os.environ.get("S2S_INTERNAL_TOKEN", ""),
        )
    )
    # 数据面负载均衡的现状（spec §7）：模式、可用上游数、可用能力并集。
    states = ops_instance_monitor.snapshot().values()
    healthy = [
        s for s in states if s.enabled and s.status in ("online", "degraded")
    ]
    capabilities = sorted({c for s in states for c in s.capabilities})
    catalog_commit, catalog_error = _catalog_state()
    registry_ok, registry_error = _registry_state()
    return {
        "profile": profile,
        "catalogCommit": catalog_commit,
        # 参数目录未播种时如实报告（目录读取已是 fail-closed，状态页保持 200）。
        "catalogError": catalog_error,
        "validatorMode": validator_service.mode(),
        "db": "ok" if db_ok else "unavailable",
        "pipeline": "ok" if _pipeline_ok(info, reachable) else "unreachable",
        "internalTokenConfigured": bool(os.environ.get("S2S_INTERNAL_TOKEN", "").strip()),
        "allocatorMode": allocator.mode,
        "instancesRegistered": instances_registered,
        "seedConfigured": bool(allocator.seed_path.strip()),
        "consoleId": allocator.resolved_console_id,
        "secretsConsistent": bool(secrets_consistent),
        "lbMode": console.lb_mode,
        "lbUpstreams": len(healthy),
        "lbCapabilities": capabilities,
        # 配置面（spec 2026-11-17 §6.3）：配置值来自库还是 env、配置库是否可用。
        "configSource": _config_source_summary(),
        "configDbOk": config_store.db_ok,
        # 配置项登记表派生自元数据表；未播种时这里为 false 并给出原因。
        "configCatalogOk": registry_ok,
        "configCatalogError": registry_error,
        # 运行时注册表是否已落库（落库后控制台重启不丢状态）。
        "registryRuntimePersisted": bool(db_ok),
    }
