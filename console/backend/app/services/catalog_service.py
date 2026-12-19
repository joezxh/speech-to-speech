"""参数目录（parameters 段）读取层——唯一来源是 console 数据库 `meta_catalog_entry`。

目录是纯元数据：每个参数是什么、值从哪来、暴露到什么层级。它从不说参数落在部署
YAML 的哪个位置——那是 `layout_service` 的事，因为目录的 `stage` 是文档分组而非位置。

**fail-closed（2026-12-17）**：参数声明文件 `parameter-catalog.yaml` 已不再是运行时
依赖，表未播种或读库失败一律抛 `CatalogNotSeeded` / `CatalogError`，不再静默降级到
盘上文件——元数据不可用时继续渲染只会让下发物与审核内容不一致。目录 YAML 降级为
播种材料（`docs/scene/parameter-catalog-seed.sql` / `scripts/generate_catalog_seed_sql.py`）。
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.exc import SQLAlchemyError

from app.schemas.common import json_safe

# Ordered least to most privileged. `filtered()` treats a level as cumulative:
# requesting `advanced` returns basic + advanced.
EXPOSURE_LEVELS = ("basic", "advanced", "expert", "ops")
_RANK = {level: rank for rank, level in enumerate(EXPOSURE_LEVELS)}

EXPECTED_SCHEMA = "s2s-parameter-catalog-v1"

#: 未播种 / 全部软删 / 读库失败时统一抛出的错误类型；调用方据此回 503。
NOT_SEEDED_HINT = (
    "meta_catalog_entry 未播种：请先执行 docs/scene/parameter-catalog-seed.sql "
    "（或用 scripts/generate_catalog_seed_sql.py 重新生成后灌库）"
)


class CatalogError(RuntimeError):
    """目录不可用（读库失败、条目不合法等）。"""


class CatalogNotSeeded(CatalogError):
    """元数据表里没有任何可用条目——部署错误，不是可以降级的运行时状态。"""


@dataclass(frozen=True)
class Entry:
    stage: str
    backend: str | None
    name: str
    type: str
    default: Any
    choices: tuple[str, ...] = ()
    required: bool = False
    effect: str = ""
    exposure: str = "expert"
    impact: str = ""
    change_cost: str = ""
    risk: str = ""
    source_ref: str = ""
    source_priority: tuple[str, ...] = ()
    # Task 19：面向人的说明/作用域/产品基线/锚点。
    what: str = ""
    scope: str = ""
    product_baseline: Any = None
    anchor: str = ""
    capability_key: str | None = None
    value_source: str = "static"
    depends_on: tuple[Any, ...] = ()
    mutex_group: str | None = None
    default_policy: str = "model_then_catalog"
    unit: str | None = None
    step: float | None = None
    ui_group: str | None = None
    capability_order: int = 0

    @property
    def key(self) -> str:
        """The patch key shape the API uses: `<stage>.<name>`.

        Ambiguous when one stage holds several blocks of the same kind; `layout`
        refuses those rather than guessing a block.
        """
        return f"{self.stage}.{self.name}"

    def as_json(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "stage": self.stage,
            "backend": self.backend,
            "name": self.name,
            "type": self.type,
            "default": json_safe(self.default),
            "choices": [json_safe(choice) for choice in self.choices],
            "required": self.required,
            "effect": self.effect,
            "exposure": self.exposure,
            "impact": self.impact,
            "change_cost": self.change_cost,
            "risk": self.risk,
            "source_ref": self.source_ref,
            "source_priority": list(self.source_priority),
            "what": self.what,
            "scope": self.scope,
            "product_baseline": json_safe(self.product_baseline),
            "anchor": self.anchor,
        }


@dataclass
class Catalog:
    available: bool
    hint: str = ""
    path: str = ""
    schema: str = ""
    generated_from: str = ""
    generated_at: str = ""
    entries: list[Entry] = field(default_factory=list)
    # `<stage>.<name>` that more than one backend defines with a different
    # default: `llm.model_name` is `Qwen/Qwen3.5-4B` for the local backend and
    # `gpt-5.6-terra` for responses-api. Not a defect — a profile serves each
    # stage with exactly one backend, so only one variant can ever be located.
    variant_keys: list[str] = field(default_factory=list)

    def by_key(self) -> dict[str, Entry]:
        """First entry per key.

        Ambiguous for `variant_keys`, where the backend decides which default
        applies. Use `entries_for()` there.
        """
        index: dict[str, Entry] = {}
        for entry in self.entries:
            index.setdefault(entry.key, entry)
        return index

    def entries_for(self, key: str) -> list[Entry]:
        """Every backend variant sharing `key`."""
        return [entry for entry in self.entries if entry.key == key]

    def filtered(self, *, exposure: str | None = None, stage: str | None = None) -> list[Entry]:
        """Entries up to and including `exposure`, optionally one stage only."""
        if exposure is None:
            limit = len(EXPOSURE_LEVELS) - 1
        else:
            limit = _RANK.get(exposure, -1)
            if limit < 0:
                raise CatalogError(f"unknown exposure {exposure!r}")
        selected = []
        for entry in self.entries:
            rank = _RANK.get(entry.exposure, -1)
            # An unknown exposure is a catalog defect; excluding it is safer than
            # letting a typo silently widen the console.
            if rank < 0 or rank > limit:
                continue
            if stage and entry.stage != stage:
                continue
            selected.append(entry)
        return selected


# 读整表是几百行的固定开销，条目只在元数据 CRUD 时变；按 (行数, 最大 updated_at)
# 做缓存键、2 秒 TTL，写端点再调 `invalidate()` 立即失效。
_TTL_S = 2.0
_lock = threading.Lock()
_cache: tuple[tuple[int, str], Catalog] | None = None
_cached_until = 0.0


def _default_session_factory():
    # 延迟导入：app.db.database 依赖 app.config.database，模块级导入会成环。
    from app.db.database import SessionLocal

    return SessionLocal


def invalidate() -> None:
    """写端点调用后立即失效本进程缓存。"""
    global _cache, _cached_until
    with _lock:
        _cache = None
        _cached_until = 0.0


def _db_version(session) -> tuple[int, str]:
    """未软删行的 (行数, 最大 updated_at)，只做缓存键。

    刻意不用 `coalesce(max(updated_at), '')`：那在 PostgreSQL 上是
    `coalesce(timestamp, text)`，直接类型报错。
    """
    from sqlalchemy import func, select

    from app.models.meta_catalog import MetaCatalogEntry

    row = session.execute(
        select(func.count(), func.max(MetaCatalogEntry.updated_at))
        .where(MetaCatalogEntry.is_deleted.is_(False))
    ).one()
    return int(row[0]), str(row[1] or "")


def _entry_from_row(row) -> Entry:
    return Entry(
        stage=row.stage,
        backend=row.backend,
        name=row.name,
        type=row.param_type,
        default=row.default_value,
        choices=tuple(row.choices_json or ()),
        required=bool(row.is_required),
        effect=row.effect or "",
        exposure=row.exposure,
        impact=row.impact or "",
        change_cost=row.change_cost or "",
        risk=row.risk or "",
        source_ref=row.source_ref or "",
        source_priority=tuple(row.source_priority or ()),
        what=row.what or "",
        scope=row.scope or "",
        product_baseline=row.product_baseline,
        anchor=row.anchor or "",
        capability_key=getattr(row, "capability_key", None),
        value_source=getattr(row, "value_source", "static") or "static",
        depends_on=tuple(getattr(row, "depends_on", None) or ()),
        mutex_group=getattr(row, "mutex_group", None),
        default_policy=getattr(row, "default_policy", "model_then_catalog") or "model_then_catalog",
        unit=getattr(row, "unit", None),
        step=getattr(row, "step", None),
        ui_group=getattr(row, "ui_group", None),
        capability_order=int(getattr(row, "capability_order", 0) or 0),
    )


def _load_from_db() -> tuple[tuple[int, str], Catalog]:
    """从 meta_catalog_entry 读全部未删除条目；表无可用行抛 CatalogNotSeeded。

    版本查询与读行共用一个 session：`_default_session_factory()()` 单独开一次
    会在生产上漏一个不关闭的 session。
    """
    from sqlalchemy import func, select

    from app.models.meta_catalog import MetaCatalogEntry

    factory = _default_session_factory()
    try:
        with factory() as session:
            version = _db_version(session)
            total = session.scalar(select(func.count()).select_from(MetaCatalogEntry))
            rows = session.scalars(
                select(MetaCatalogEntry)
                .where(MetaCatalogEntry.is_deleted.is_(False))
                .order_by(MetaCatalogEntry.id)
            ).all()
    except Exception as exc:  # noqa: BLE001 - factory() 本身也可能失败
        # 读库失败同样是 fail-closed：没有可回退的目录文件了。
        raise CatalogError(f"读取 meta_catalog_entry 失败：{exc}") from exc

    if not rows:
        if not total:
            raise CatalogNotSeeded(NOT_SEEDED_HINT)
        raise CatalogNotSeeded(
            f"meta_catalog_entry 的 {int(total)} 行全部已软删：目录无可用条目，"
            "请在控制台元数据页恢复条目"
        )

    entries: list[Entry] = []
    variants: list[str] = []
    seen: set[str] = set()
    for row in rows:
        entry = _entry_from_row(row)
        if entry.key in seen and entry.key not in variants:
            variants.append(entry.key)
        seen.add(entry.key)
        entries.append(entry)

    return version, Catalog(
        available=True,
        path="db",
        schema=EXPECTED_SCHEMA,
        generated_from=str(rows[0].generated_from or ""),
        generated_at=str(rows[0].generated_at or ""),
        entries=entries,
        variant_keys=variants,
    )


def load() -> Catalog:
    """参数目录（parameters 段）；唯一来源 `meta_catalog_entry`。

    fail-closed：未播种、全部软删、读库失败都抛 `CatalogNotSeeded` / `CatalogError`，
    没有盘上文件可回退——参数元数据不可用时控制台必须显式失败，而不是拿一份
    没人审核过的目录去渲染下发物。
    """
    global _cache, _cached_until

    now = time.monotonic()
    with _lock:
        if _cache is not None and now < _cached_until:
            return _cache[1]

    version, loaded = _load_from_db()

    with _lock:
        _cache = (version, loaded)
        _cached_until = time.monotonic() + _TTL_S
    return loaded
