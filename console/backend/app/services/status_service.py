"""A.11: what the console needs before it renders anything at all."""

from __future__ import annotations

import os
from typing import Any

from sqlalchemy import text

from app.config import _schema, allocator, auth, console
from app.config import store as config_store
from app.repositories.bas_instance_repository import BasInstanceRepository
from app.repositories.cfg_version_repository import CfgVersionRepository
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


def snapshot(db, profile: str) -> dict[str, Any]:
    """Never raises for a downstream failure: A.11 wants a 200 with the facts."""
    db_ok = _db_ok(db)
    latest = CfgVersionRepository(db).latest_live(profile) if db_ok else None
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
    return {
        "profile": profile,
        "version": int(latest.version) if latest else None,
        "status": latest.status if latest else "unknown",
        "catalogCommit": catalog_service.load().generated_from,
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
        "configSource": config_store.source_summary(),
        "configDbOk": config_store.db_ok,
        # 配置项登记表派生自参数目录；目录不可用时登记表为空，配置面整体退回 env。
        "configCatalogOk": _schema.CATALOG_OK,
        # 运行时注册表是否已落库（落库后控制台重启不丢状态）。
        "registryRuntimePersisted": bool(db_ok),
    }
