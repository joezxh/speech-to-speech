"""Profile 配置的纯渲染/校验辅助。

原 A.5/A.6 的 publish / rollback / recover_pending（写盘、备份、重启、回滚、
版本台账）已随 ``cfg_version`` 一并移除；这里只保留仍被草稿校验、机器配置、
目录与运行时读取共用的纯函数。

2026-12-17 起渲染基底来自 console 数据库 `cfg_profile_doc`，盘上的
`config/<profile>.yaml` 与 `<profile>.env` 只作首次导入种子
（`scripts/import_profile_docs.py`）——运行时不再读盘上配置文件。
"""

from __future__ import annotations

import copy
import os
from dataclasses import dataclass, field
from typing import Any

import yaml
from loguru import logger

from app.core.errors import ApiError
from app.services import catalog_service, renderer_service, validator_service

IMPORT_HINT = (
    "请先运行 scripts/import_profile_docs.py 把 config/<profile>.yaml 与 .env 导入 cfg_profile_doc"
)


@dataclass(frozen=True)
class Rendered:
    """What a set of values turns into, before anything is written."""

    text: str
    values: dict[str, Any]
    applied: list[str] = field(default_factory=list)
    env_text: str | None = None
    expected_size: int | None = None
    resolved: dict[str, Any] = field(default_factory=dict)
    warnings: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class ProfileDoc:
    """`cfg_profile_doc` 一行的库外快照（session 关闭后仍可安全读）。"""

    profile: str
    document: dict[str, Any]
    env: dict[str, Any]
    source: str = ""


def _default_session_factory():
    # 延迟导入：app.db.database 依赖 app.config.database，模块级导入会成环。
    from app.db.database import SessionLocal

    return SessionLocal


def profile_doc(profile: str) -> ProfileDoc | None:
    """配置档基底（唯一来源 `cfg_profile_doc`）；没有导入返回 None。"""
    from app.models.cfg_profile_doc import CfgProfileBaseline

    factory = _default_session_factory()
    with factory() as session:
        row = session.get(CfgProfileBaseline, profile)
        if row is None:
            return None
        return ProfileDoc(
            profile=row.profile,
            document=dict(row.document or {}),
            env=dict(row.env or {}),
            source=row.source or "",
        )


def require_profile(profile: str) -> dict[str, Any]:
    """配置档基底文档（深拷贝，调用方可原地改）；未导入 → 404。"""
    doc = profile_doc(profile)
    if doc is None:
        raise ApiError("unknown_profile", f"profile {profile!r} 不在 cfg_profile_doc；{IMPORT_HINT}", 404)
    return copy.deepcopy(doc.document)


def require_profile_env(profile: str) -> dict[str, Any]:
    """配置档基底 `.env` 键值（深拷贝）；未导入 → 404。"""
    doc = profile_doc(profile)
    if doc is None:
        raise ApiError("unknown_profile", f"profile {profile!r} 不在 cfg_profile_doc；{IMPORT_HINT}", 404)
    return copy.deepcopy(doc.env)


def env_text_from_pairs(pairs: dict[str, Any]) -> str:
    """DB 基底 env 键值 → `.env` 文本（保留插入顺序，便于 diff）。"""
    if not pairs:
        return ""
    return "".join(f"{key}={value}\n" for key, value in pairs.items())


def entries() -> dict[str, catalog_service.Entry]:
    """参数目录（唯一来源 DB）；未播种/读库失败 → 503，不做任何降级。"""
    try:
        loaded = catalog_service.load()
    except catalog_service.CatalogError as exc:
        raise ApiError("catalog_not_seeded", str(exc), 503) from exc
    if not loaded.available:  # 防御：load() 已是 fail-closed，这里只剩理论分支
        raise ApiError("catalog_unavailable", loaded.hint or "catalog not available", 503)
    return loaded.by_key()


def live_version(profile: str, versions=None) -> int:
    """版本台账已移除：所有草稿的基线统一为 0。"""
    return 0


def render(profile: str, values: dict[str, Any], *, environ: dict[str, str] | None = None) -> Rendered:
    """`cfg_profile_doc` 基底 plus `values`, validated. Nothing is written."""
    known = entries()
    base = require_profile(profile)
    yaml_patches, env_patches = renderer_service.split_patches(values, known)
    text, applied, refused = renderer_service.render_yaml(base, profile, yaml_patches, known)
    if refused:
        raise ApiError(
            "invalid_parameter",
            "some parameters have no place in this profile's YAML",
            400,
            detail=refused,
        )

    env_text: str | None = None
    if env_patches:
        existing = env_text_from_pairs(require_profile_env(profile))
        env_text, _ = renderer_service.render_env(existing, env_patches)

    merged = {**os.environ, **renderer_service.parse_env(env_text or ""), **(environ or {})}
    result = validator_service.validate(
        text, profile, entries=known, patches=values, environ=merged, vram_gb=vram_budget()
    )
    if not result["ok"]:
        raise ApiError(
            validation_code(result["errors"]),
            "the rendered profile does not pass validation",
            422,
            detail=result["errors"],
        )

    return Rendered(
        text=text,
        values=values,
        applied=applied,
        env_text=env_text,
        expected_size=expected_size(result, text, profile),
        resolved=result["resolved"],
        warnings=result["warnings"],
    )


def validation_code(errors: list[dict[str, Any]]) -> str:
    for error in errors:
        if error.get("field") == "runtime.num_pipelines" and error.get("details"):
            return "vram_budget_exceeded"
    return "validation_failed"


def expected_size(result: dict[str, Any], text: str, profile: str) -> int | None:
    count = (result.get("resolved") or {}).get("num_pipelines")
    if type(count) is int:
        return count
    try:
        document = yaml.safe_load(text) or {}
    except yaml.YAMLError:
        return None
    pipeline = (document.get("pipelines") or {}).get(profile)
    if not isinstance(pipeline, dict):
        return None
    count = pipeline.get("num_pipelines", 1)
    return count if type(count) is int else None


def _float_env(name: str) -> float | None:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        logger.warning("ignoring {}={!r}: not a number", name, raw)
        return None


def vram_budget() -> float | None:
    return _float_env("PARAM_VRAM_GB")


def health_timeout() -> float:
    return _float_env("PARAM_HEALTH_TIMEOUT") or 180.0
