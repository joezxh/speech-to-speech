"""配置项登记表（spec 2026-11-17 §4.1，2026-12-17 起唯一来源为 console 数据库）。

**登记表从元数据表派生。** `meta_catalog_console_entry` 是键集合、类型、取值域与
说明的唯一真源；本模块只做"元数据行 → ConfigItem"的翻译，不再手写第二份键清单，
也不再读盘上的 `parameter-catalog.yaml`（它降级为播种材料）。两边漂移由
`console/backend/scripts/validate_catalog_schema.py` 在 CI 里挡住（DB 表 ↔ 登记表
双向一致）。

**只有登记在册的键能进 `param_config` 表。** 这张表是白名单，不是任意键值袋：
控制台自己的配置面（探针节奏、LB 开关、路径、上限……）都能在线改。

**fail-closed。** 元数据表未播种或读库失败一律抛 `SchemaNotSeeded`——没有可回退的
目录文件，拿一份没人审核过的登记表去解析配置只会让下发物与审核内容不一致。
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any

from loguru import logger

STR, INT, FLOAT, BOOL = "str", "int", "float", "bool"

# 目录里的 type 词汇 → 登记表的取值类型。
TYPE_BY_CATALOG_TYPE = {
    "string": STR,
    "integer": INT,
    "float": FLOAT,
    "boolean": BOOL,
}

# 目录里的 effect 词汇：startup = 改完要重启控制台才生效。
EFFECT_STARTUP = "startup"

#: 未播种时给运维的提示（与 catalog_service.NOT_SEEDED_HINT 同一份播种 SQL）。
NOT_SEEDED_HINT = (
    "cfg_config 未播种：请先执行参数目录播种 SQL（或用 scripts/generate_catalog_seed_sql.py 重新生成后灌库）"
)


class SchemaError(RuntimeError):
    """登记表不可用。"""


class SchemaNotSeeded(SchemaError):
    """元数据表未播种或读库失败——部署错误，不是可以降级的运行时状态。"""


@dataclass(frozen=True)
class ConfigItem:
    """一个可在线修改的配置项。"""

    section: str
    attr: str
    env: str
    value_type: str
    description: str
    choices: tuple[str, ...] = ()
    minimum: float | None = None
    maximum: float | None = None
    # 启动期语义（是否起巡检任务、是否注册路由、是否播种）改完要重启控制台。
    restart_required: bool = False

    @property
    def key(self) -> str:
        return f"{self.section}.{self.attr}"

    @property
    def hot(self) -> bool:
        """不重启控制台也能生效。"""
        return not self.restart_required


# ── 懒加载 + TTL 缓存（设计 2026-12-07 §3.2）──────────────────────────────
# DB 是真源且前端可改，运行中的控制台必须能感知变更：懒加载 + TTL + 写后失效。
# 懒加载同时保证**模块导入期不碰库**——`alembic env.py` 会 `from app.config
# import database`，新库上表还没建，导入期查库会让迁移跑不起来。
_TTL_S = 2.0

_lock = threading.Lock()
_cached_items: tuple[ConfigItem, ...] | None = None
_cached_by_key: dict[str, ConfigItem] = {}
_cached_by_section_attr: dict[tuple[str, str], ConfigItem] = {}
_cached_source: str = "none"
_cached_until = 0.0


def _default_session_factory():
    # 延迟导入：app.db.database 依赖 app.config.database，模块级导入会成环。
    from app.db.database import SessionLocal

    return SessionLocal


def _item_from_row(row) -> ConfigItem:
    """把一条 meta_catalog_console_entry 行翻译成登记项。"""
    return ConfigItem(
        section=row.stage,
        attr=row.name,
        env=row.env_name,
        value_type=TYPE_BY_CATALOG_TYPE.get(row.param_type, STR),
        description=row.what or "",
        choices=tuple(str(choice) for choice in (row.choices_json or ())),
        minimum=row.minimum,
        maximum=row.maximum,
        restart_required=row.effect == EFFECT_STARTUP,
    )


def _load_items_from_db() -> tuple[tuple[ConfigItem, ...], bool]:
    """从 `cfg_config` 的定义列直接读取配置登记项。"""
    factory = _default_session_factory()
    from sqlalchemy import select

    from app.models.cfg_config import CfgConfig

    try:
        with factory() as session:
            rows = session.scalars(
                select(CfgConfig).order_by(CfgConfig.stage, CfgConfig.config_key)
            ).all()
    except Exception as exc:  # noqa: BLE001 - 读库失败同样 fail-closed
        raise SchemaNotSeeded(f"读取 cfg_config 配置定义失败：{exc}") from exc

    items: list[ConfigItem] = []
    for row in rows:
        try:
            items.append(
                ConfigItem(
                    section=row.stage or "general",
                    attr=row.config_key,
                    env=row.env_name or row.config_key.upper(),
                    value_type=TYPE_BY_CATALOG_TYPE.get(row.param_type, STR),
                    description=row.description or "",
                    choices=tuple(str(choice) for choice in (row.choices_json or ())),
                    minimum=row.minimum,
                    maximum=row.maximum,
                    restart_required=bool(row.restart_required),
                )
            )
        except ValueError as exc:
            logger.error(f"配置项无法登记，已跳过：{exc}")
    return tuple(items), bool(rows)


def _rebuild(items: tuple[ConfigItem, ...], source: str) -> None:
    global _cached_items, _cached_by_key, _cached_by_section_attr, _cached_source
    _cached_items = items
    _cached_by_key = {item.key: item for item in items}
    _cached_by_section_attr = {(item.section, item.attr): item for item in items}
    _cached_source = source


def _load() -> None:
    """填充缓存：只读 DB。表完全空或读库失败 → 抛 SchemaNotSeeded。"""
    items, table_has_rows = _load_items_from_db()
    if not table_has_rows:
        raise SchemaNotSeeded(NOT_SEEDED_HINT)
    _rebuild(items, "db")  # items 可能是 () —— 全软删也是 db 来源


def _ensure() -> None:
    global _cached_until
    now = time.monotonic()
    with _lock:
        if _cached_items is not None and now < _cached_until:
            return
        _load()
        _cached_until = time.monotonic() + _TTL_S


def items() -> tuple[ConfigItem, ...]:
    """全部登记项（唯一来源 DB）。"""
    _ensure()
    with _lock:
        return _cached_items or ()


def catalog_ok() -> bool:
    """登记表是否可用（未播种会抛 SchemaNotSeeded，不返回 False）。"""
    return bool(items())


def catalog_source() -> str:
    """当前元数据来源：'db'（全软删时同样是 db，登记表为空）。"""
    _ensure()
    with _lock:
        return _cached_source


def invalidate() -> None:
    """写端点调用后立即失效本进程缓存。"""
    global _cached_items, _cached_until
    with _lock:
        _cached_items = None
        _cached_until = 0.0


def item_by_key(key: str) -> ConfigItem | None:
    """按 `section.attr` 取登记项；未登记返回 None（不允许进表）。"""
    _ensure()
    with _lock:
        return _cached_by_key.get(key)


def item_for(section: str, attr: str) -> ConfigItem | None:
    """按分区与属性名取登记项。"""
    _ensure()
    with _lock:
        return _cached_by_section_attr.get((section, attr))


def items_for_section(section: str) -> list[ConfigItem]:
    return [item for item in items() if item.section == section]


def _choice_text(item: ConfigItem, value: Any) -> str:
    """取值的字符串形态，用来和取值域比对。"""
    if item.value_type == BOOL:
        return "true" if value else "false"
    return str(value)


def coerce(item: ConfigItem, raw: str):
    """把库里的字符串按登记类型转成 Python 值，并校验取值域。

    非法值抛 ValueError——写 API 据此回 400，且整批不落库。
    """
    text = ("" if raw is None else str(raw)).strip()
    value: Any
    if item.value_type == BOOL:
        low = text.lower()
        if low in ("1", "true", "yes", "on"):
            value = True
        elif low in ("0", "false", "no", "off", ""):
            value = False
        else:
            raise ValueError(f"{item.key} 期望布尔值，收到 {raw!r}")
    elif item.value_type in (INT, FLOAT):
        try:
            value = int(text) if item.value_type == INT else float(text)
        except ValueError as exc:
            raise ValueError(f"{item.key} 期望 {item.value_type}，收到 {raw!r}") from exc
        if item.minimum is not None and value < item.minimum:
            raise ValueError(f"{item.key} 不得小于 {item.minimum}")
        if item.maximum is not None and value > item.maximum:
            raise ValueError(f"{item.key} 不得大于 {item.maximum}")
    else:
        value = text

    if item.choices and _choice_text(item, value) not in item.choices:
        raise ValueError(f"{item.key} 只能是 {', '.join(item.choices)} 之一，收到 {raw!r}")
    return value


def render(item: ConfigItem, value) -> str:
    """把 Python 值转成入库用的字符串。"""
    if item.value_type == BOOL:
        return "true" if value else "false"
    return str(value)
