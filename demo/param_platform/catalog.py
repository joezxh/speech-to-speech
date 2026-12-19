"""参数目录读取层（demo 控制台）。

2026-12-17：参数目录的**唯一来源是 console 数据库**（`meta_catalog_entry` /
`meta_catalog_console_entry`），本 demo 控制台不再读盘上的 `parameter-catalog.yaml`。
目录在这里恒为「不可用」——`/admin/catalog` 回 503 并给出提示，发布链路走既有的
「目录不可用」分支；控制台本体（`console/`）才是参数面的入口。

保留 `Entry` / `Catalog` / `EXPOSURE_LEVELS` 等形状，是为了让 API 层与页面不必跟着
改签名。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger("s2s.params")

# Ordered least to most privileged. `filtered()` treats a level as cumulative:
# requesting `advanced` returns basic + advanced.
EXPOSURE_LEVELS = ("basic", "advanced", "expert", "ops")
_RANK = {level: rank for rank, level in enumerate(EXPOSURE_LEVELS)}

EXPECTED_SCHEMA = "s2s-parameter-catalog-v1"

UNAVAILABLE_HINT = (
    "参数目录已迁到 console 数据库（meta_catalog_entry）：请在控制台查看与维护，"
    "本 demo 控制台不再读取 parameter-catalog.yaml"
)


class CatalogError(RuntimeError):
    """The catalog cannot be used."""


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

    @property
    def key(self) -> str:
        """The patch key shape the API uses: `<stage>.<name>`."""
        return f"{self.stage}.{self.name}"

    def as_json(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "stage": self.stage,
            "backend": self.backend,
            "name": self.name,
            "type": self.type,
            "default": self.default,
            "choices": list(self.choices),
            "required": self.required,
            "effect": self.effect,
            "exposure": self.exposure,
            "impact": self.impact,
            "change_cost": self.change_cost,
            "risk": self.risk,
            "source_ref": self.source_ref,
            "source_priority": list(self.source_priority),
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
    variant_keys: list[str] = field(default_factory=list)

    def by_key(self) -> dict[str, Entry]:
        index: dict[str, Entry] = {}
        for entry in self.entries:
            index.setdefault(entry.key, entry)
        return index

    def entries_for(self, key: str) -> list[Entry]:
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
            if rank < 0 or rank > limit:
                continue
            if stage and entry.stage != stage:
                continue
            selected.append(entry)
        return selected


def load(path: Path | None = None) -> Catalog:
    """恒为不可用：目录只存在于 console 数据库。

    `path` 形参保留是为了不打断既有调用方签名。
    """
    return Catalog(available=False, hint=UNAVAILABLE_HINT)


def default_path() -> Path | None:
    """恒为 None：不再解析盘上的目录文件。"""
    return None
