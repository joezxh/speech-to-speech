"""Load `parameter-catalog.yaml` and expose it to the console.

The catalog is metadata only: what each parameter is, where it comes from, how
exposed it is. It never says where a parameter lives in the deployment YAML —
that is `layout.py`'s job, because the catalog's `stage` is a documentation
grouping rather than a location.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from loguru import logger

from app.config import console
from app.schemas.common import json_safe

# Ordered least to most privileged. `filtered()` treats a level as cumulative:
# requesting `advanced` returns basic + advanced.
EXPOSURE_LEVELS = ("basic", "advanced", "expert", "ops")
_RANK = {level: rank for rank, level in enumerate(EXPOSURE_LEVELS)}

EXPECTED_SCHEMA = "s2s-parameter-catalog-v1"


class CatalogError(RuntimeError):
    """The file exists but cannot be used as a catalog."""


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
    # Task 19：面向人的说明/作用域/产品基线/锚点（可选，允许旧目录文件无这些键）。
    what: str = ""
    scope: str = ""
    product_baseline: Any = None
    anchor: str = ""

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


# Parsing 88 KB of YAML on every console refresh is wasteful, and the file only
# changes when someone edits it, so cache on (path, mtime). The DB side reads the
# whole table, so it is cached under (source, version) with a short TTL that
# `invalidate()` drops immediately after a write.
_TTL_S = 2.0
_lock = threading.Lock()
_cache: tuple[str, tuple[int, str], Catalog] | None = None
_cached_until = 0.0
_file_cache: dict[Path, tuple[float, Catalog]] = {}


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
        _file_cache.clear()


def _db_version(session) -> tuple[int, str]:
    """未软删行的 (行数, 最大 updated_at)，只做缓存键。

    刻意不用 `coalesce(max(updated_at), '')`：那在 PostgreSQL 上是
    `coalesce(timestamp, text)`，直接类型报错，DB 优先会静默降级回文件。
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
    )


def _load_from_db() -> tuple[tuple[int, str], Catalog | None]:
    """从 meta_catalog_entry 读全部未删除条目；表空返回 (版本, None)。

    版本查询与读行共用一个 session：`_default_session_factory()()` 单独开一次
    会在生产上漏一个不关闭的 session。
    """
    from sqlalchemy import select

    from app.models.meta_catalog import MetaCatalogEntry

    factory = _default_session_factory()
    with factory() as session:
        version = _db_version(session)
        rows = session.scalars(
            select(MetaCatalogEntry)
            .where(MetaCatalogEntry.is_deleted.is_(False))
            .order_by(MetaCatalogEntry.id)
        ).all()
        if not rows:
            return version, None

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


def _load_file(target: Path) -> tuple[float | None, Catalog]:
    """按 (path, mtime) 缓存读文件；stat 不到时返回 (None, 不可用目录)。

    stat 和 YAML 解析（~88KB）放在锁外，避免长持锁阻塞其他 load() 调用；
    只有 cache dict 的 get/set 用 `_lock` 保护（invalidate() 也在同一把锁里
    做 clear）。
    """
    try:
        mtime = target.stat().st_mtime
    except OSError as exc:
        return None, Catalog(available=False, hint=f"cannot stat {target}: {exc}")

    with _lock:
        cached = _file_cache.get(target)
        if cached and cached[0] == mtime:
            return mtime, cached[1]

    try:
        loaded = _read(target)
    except CatalogError as exc:
        logger.warning("catalog {} rejected: {}", target, exc)
        loaded = Catalog(available=False, path=str(target), hint=str(exc))

    with _lock:
        _file_cache[target] = (mtime, loaded)
    return mtime, loaded


def load(path: Path | None = None) -> Catalog:
    """无 path 时 DB 优先（整表），表空或读库失败回退文件。

    显式 `path` 是「就按这个文件读」的契约（离线校验脚本与目录单测依赖它），
    所以它完全跳过 DB，也不进全局 TTL 缓存。
    """
    global _cache, _cached_until

    if path is not None:
        return _load_file(path)[1]

    now = time.monotonic()
    with _lock:
        if _cache is not None and now < _cached_until:
            return _cache[2]

    try:
        version, loaded = _load_from_db()
        source = "db"
    except Exception as exc:  # 读库失败不是故障：降级到文件
        logger.warning("读取元数据表失败，本次回退参数目录文件：{}", exc)
        version = (0, "")
        loaded = None
        source = "file"

    if loaded is None:
        target = default_path()
        if target is None:
            loaded = Catalog(
                available=False,
                hint="no parameter-catalog.yaml found; set PARAM_CATALOG_PATH",
            )
            source = "none"
        else:
            mtime, loaded = _load_file(target)
            source = "none" if mtime is None else "file"
            version = (0, "" if mtime is None else str(mtime))

    with _lock:
        _cache = (source, version, loaded)
        _cached_until = time.monotonic() + _TTL_S
    return loaded


def default_path() -> Path | None:
    """The one file the deployment mounted read-only (spec §12 R17).

    No search path: "whichever catalog happens to sit on disk" is how a console
    ends up editing a plan the running container never read.
    """
    candidate = Path(console.param_catalog_path)
    return candidate if candidate.is_file() else None


def _read(target: Path) -> Catalog:
    try:
        document = yaml.safe_load(target.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise CatalogError(f"cannot parse {target.name}: {exc}") from exc

    if not isinstance(document, dict):
        raise CatalogError(f"{target.name} must be a mapping at the top level")

    schema = str(document.get("schema") or "")
    if schema != EXPECTED_SCHEMA:
        # A silently accepted wrong schema means every field name below is a
        # guess, which is worse than refusing the file.
        raise CatalogError(f"{target.name} schema is {schema!r}, expected {EXPECTED_SCHEMA!r}")

    raw = document.get("parameters")
    if not isinstance(raw, list) or not raw:
        raise CatalogError(f"{target.name} has no `parameters` list")

    entries: list[Entry] = []
    variants: list[str] = []
    seen: set[str] = set()
    for position, row in enumerate(raw):
        entry = _entry(row, position, target)
        if entry.key in seen and entry.key not in variants:
            variants.append(entry.key)
        seen.add(entry.key)
        entries.append(entry)

    if variants:
        logger.info(
            "catalog defines {} key(s) in more than one backend: {}",
            len(variants),
            ", ".join(variants),
        )

    return Catalog(
        available=True,
        path=str(target),
        schema=schema,
        generated_from=str(document.get("generated_from") or ""),
        generated_at=str(document.get("generated_at") or ""),
        entries=entries,
        variant_keys=variants,
    )


def _entry(row: Any, position: int, target: Path) -> Entry:
    if not isinstance(row, dict):
        raise CatalogError(f"{target.name} entry #{position} is not a mapping")
    stage = str(row.get("stage") or "").strip()
    name = str(row.get("name") or "").strip()
    if not stage or not name:
        raise CatalogError(f"{target.name} entry #{position} lacks stage or name")

    exposure = str(row.get("exposure") or "").strip()
    if exposure not in _RANK:
        raise CatalogError(
            f"{target.name} entry {stage}.{name} has exposure {exposure!r}, "
            f"expected one of {', '.join(EXPOSURE_LEVELS)}"
        )

    return Entry(
        stage=stage,
        backend=row.get("backend"),
        name=name,
        type=str(row.get("type") or "").strip(),
        default=row.get("default"),
        choices=tuple(row.get("choices") or ()),
        required=bool(row.get("required")),
        effect=str(row.get("effect") or ""),
        exposure=exposure,
        impact=str(row.get("impact") or ""),
        change_cost=str(row.get("change_cost") or ""),
        risk=str(row.get("risk") or ""),
        source_ref=str(row.get("source_ref") or ""),
        source_priority=tuple(row.get("source_priority") or ()),
        what=str(row.get("what") or ""),
        scope=str(row.get("scope") or ""),
        product_baseline=row.get("product_baseline"),
        anchor=str(row.get("anchor") or ""),
    )
