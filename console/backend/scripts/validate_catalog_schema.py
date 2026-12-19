"""校验元数据表与控制台配置项登记表一致（CI 闸，spec 2026-11-17 §4.1）。

2026-12-17 起控制台配置项的**唯一真源是数据库** `meta_catalog_console_entry`；
`console/backend/app/config/_schema.py` 的登记表从这张表派生。本脚本站在表这一侧
把两份东西对着看，任何漂移都算失败：

1. **键集合一致**：表里有而登记表没有（派生漏了）算失败；
2. **取值域与类型相容**：`choices` 里的每个值都能按该条的 `type` 解析；
3. **env 名对得上 settings**：`env_name` 必须是 `pydantic-settings` 字段真实读的
   那个变量名（`validation_alias`，没有就用字段名大写），否则播种与兜底都读不到；
4. **默认值落在取值域内**：settings 的默认值必须满足 `choices` 与
   `minimum`/`maximum`，否则"库里没值 → 回退 env"这条退路会拿到非法值；
5. **每个键都有行为消费者**：`app/` 下除配置定义/通用读写层外，至少有一处
   真实读取该键（`settings.<stage>.<name>` 或键名字面量），防止"存了没人读"回流。

用法（从 `console/backend`）：

    python scripts/validate_catalog_schema.py                 # 校验当前 DATABASE_URL 指向的库
    python scripts/validate_catalog_schema.py --catalog X.yaml  # 先把该 YAML 灌进临时库再校验

不通过时打印全部问题并以非零码退出。
"""

from __future__ import annotations

import importlib
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, get_args, get_origin

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent.parent

if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

# `app.config` 没有 JWT 密钥就拒绝导入；这里只是读元数据，不需要真密钥。
os.environ.setdefault("JWT_SECRET_KEY", "catalog-schema-validator-placeholder-32b")

from app.config import _schema  # noqa: E402

BOOL_TRUE = ("1", "true", "yes", "on")
BOOL_FALSE = ("0", "false", "no", "off", "")


def load_db_entries() -> list[dict[str, Any]]:
    """读 `meta_catalog_console_entry`（未软删），转成条目字典形态。"""
    from sqlalchemy import select

    from app.db.database import SessionLocal
    from app.models.meta_catalog import MetaCatalogConsoleEntry

    with SessionLocal() as session:
        rows = session.scalars(
            select(MetaCatalogConsoleEntry)
            .where(MetaCatalogConsoleEntry.is_deleted.is_(False))
            .order_by(MetaCatalogConsoleEntry.stage, MetaCatalogConsoleEntry.name)
        ).all()
    return [
        {
            "stage": row.stage,
            "name": row.name,
            "type": row.param_type,
            "env": row.env_name,
            "choices": list(row.choices_json or []),
            "minimum": row.minimum,
            "maximum": row.maximum,
            "required": bool(row.is_required),
            "source_priority": list(row.source_priority or []),
            "effect": row.effect,
            "exposure": row.exposure,
            "impact": row.impact,
            "change_cost": row.change_cost,
            "risk": row.risk,
            "source_ref": row.source_ref,
            "what": row.what,
        }
        for row in rows
    ]


def _key(entry: dict[str, Any]) -> str:
    return f"{entry.get('stage')}.{entry.get('name')}"


def _choice_compatible(value_type: str, choice: Any) -> bool:
    """取值域里的每个值都要能被该类型解析。"""
    text = str(choice).strip()
    if value_type == _schema.BOOL:
        return text.lower() in BOOL_TRUE or text.lower() in BOOL_FALSE
    if value_type == _schema.INT:
        try:
            int(text)
        except ValueError:
            return False
        return True
    if value_type == _schema.FLOAT:
        try:
            float(text)
        except ValueError:
            return False
        return True
    return True


def _settings_field(entry: dict[str, Any]):
    """按 `source_ref` 找到 settings 类与字段（`…_app.py:AppSettings.env`）。"""
    source_ref = str(entry.get("source_ref") or "")
    if ":" not in source_ref:
        return None, None, None, "source_ref 缺少 `文件:类.字段` 形态"
    file_part, target = source_ref.split(":", 1)
    if "." not in target:
        return None, None, None, "source_ref 缺少字段名"
    class_name, attr = target.rsplit(".", 1)
    module_name = f"app.config.{Path(file_part).stem}"
    try:
        module = importlib.import_module(module_name)
        settings_cls = getattr(module, class_name)
    except (ImportError, AttributeError) as exc:
        return None, None, None, f"source_ref 指向的 {class_name} 找不到：{exc}"
    fields = getattr(settings_cls, "model_fields", {})
    field = fields.get(attr)
    if field is None:
        return None, None, None, f"{class_name} 没有字段 {attr}"
    return settings_cls, field, attr, None


def _expected_env(field) -> str:
    """pydantic-settings 真正读的环境变量名。"""
    alias = getattr(field, "validation_alias", None) or getattr(field, "alias", None)
    if isinstance(alias, str):
        return alias
    return str(field.alias or "").upper() or ""


def _expected_type(field) -> tuple[str, tuple[str, ...]]:
    """字段的类型 → (登记类型, Literal 的取值)。"""
    annotation = field.annotation
    if get_origin(annotation) is not None and str(get_origin(annotation)).endswith("Literal"):
        values = tuple(str(value) for value in get_args(annotation))
        return _schema.STR, values
    text = str(annotation)
    if "bool" in text:
        return _schema.BOOL, ()
    if "int" in text and "float" not in text:
        return _schema.INT, ()
    if "float" in text:
        return _schema.FLOAT, ()
    return _schema.STR, ()


def check_entry(entry: dict[str, Any], item) -> list[str]:
    """逐条校验目录条目本身，以及它与 settings 字段的关系。"""
    key = _key(entry)
    errors: list[str] = []

    catalog_type = str(entry.get("type") or "").strip()
    value_type = _schema.TYPE_BY_CATALOG_TYPE.get(catalog_type)
    if value_type is None:
        errors.append(f"{key}: type {catalog_type!r} 不在 {sorted(_schema.TYPE_BY_CATALOG_TYPE)} 里")
        return errors
    if value_type != item.value_type:
        errors.append(f"{key}: 登记类型 {item.value_type!r} 与目录 type {catalog_type!r} 不一致")

    if not str(entry.get("what") or "").strip():
        errors.append(f"{key}: 缺少 what（配置页与审计都靠它说明这项是什么）")

    choices = [str(choice) for choice in (entry.get("choices") or ())]
    for choice in choices:
        if not _choice_compatible(value_type, choice):
            errors.append(f"{key}: 取值 {choice!r} 与 type {catalog_type!r} 不相容")

    settings_cls, field, attr, ref_error = _settings_field(entry)
    if ref_error:
        errors.append(f"{key}: {ref_error}")
        return errors

    expected_env = _expected_env(field)
    entry_env = str(entry.get("env") or "").strip()
    if expected_env and entry_env != expected_env:
        errors.append(f"{key}: env 是 {entry_env!r}，但 settings 读的是 {expected_env!r}")
    if item.env != entry_env:
        errors.append(f"{key}: 登记表的 env {item.env!r} 与目录的 {entry_env!r} 不一致")

    expected_type, literal_values = _expected_type(field)
    if expected_type != value_type:
        errors.append(f"{key}: 目录 type {catalog_type!r} 与 settings 字段类型 {expected_type!r} 不一致")
    if literal_values and set(literal_values) != set(choices):
        errors.append(f"{key}: choices {choices} 与 Literal{literal_values} 不一致")

    default = field.get_default(call_default_factory=True)
    if default is not None:
        try:
            _schema.coerce(item, str(default))
        except ValueError as exc:
            errors.append(f"{key}: settings 默认值 {default!r} 不在取值域内（{exc}）")
    return errors


# 定义层与通用读写层不算消费者：它们只是把目录里的键搬进库、再按名读出来。
CONSUMER_EXCLUDED = {
    "app/routers/cfg_config.py",
    "app/schemas/cfg_config.py",
}

# 存量键经派生属性间接消费，字面量扫描看不到；闸只拦新增的无消费者键。
INDIRECT_CONSUMERS = frozenset({
    "allocator.console_id",        # resolved_console_id（config/__init__.py）
    "demo.load_balancer_url",      # effective_lb_url（config/__init__.py）
    "demo.speech_to_speech_url",   # pinned_url（config/__init__.py）
    "console.verifier_mode",       # 预留的验证模式开关，待业务确认后收敛
})


def _app_sources() -> list[tuple[str, str]]:
    sources: list[tuple[str, str]] = []
    for path in (BACKEND / "app").rglob("*.py"):
        rel = path.relative_to(BACKEND).as_posix()
        if rel in CONSUMER_EXCLUDED or rel.startswith("app/config/"):
            continue
        sources.append((rel, path.read_text(encoding="utf-8", errors="replace")))
    return sources


def consumer_sources(key: str) -> list[str]:
    """返回 app/ 下真实读取该键的文件（定义层与通用 CRUD 层除外）。

    消费方有两种写法：完整键字面量（"console.lb_mode"），或模块级 settings
    单例的属性链（console_settings.lb_mode / settings.console.lb_mode）。两者都认。
    """
    stage, _, name = key.partition(".")
    patterns = (
        re.compile(re.escape(key)),
        re.compile(rf"['\"]{re.escape(name)}['\"]"),
        re.compile(rf"\b[a-z][a-z0-9_]*_settings\.{re.escape(name)}\b"),
        re.compile(rf"\bsettings\.{re.escape(stage)}\.{re.escape(name)}\b"),
    )
    return [
        rel for rel, source in _app_sources()
        if any(pattern.search(source) for pattern in patterns)
    ]


def check_consumers(entries: list[dict[str, Any]]) -> list[str]:
    """每个目录键都必须有行为消费者，否则存了也没人读。"""
    errors: list[str] = []
    for entry in entries:
        key = _key(entry)
        if key in INDIRECT_CONSUMERS:
            continue
        if not consumer_sources(key):
            errors.append(f"{key}: app/ 下没有真实读取者（存了也没人读）")
    return errors


def check_consistency(entries: list[dict[str, Any]], items) -> list[str]:
    """元数据表 ↔ 登记表的一致性检查。

    两边同源（登记表从表派生），所以表里有而登记表没有 = 派生漏了；重复键也算漂移。
    """
    errors: list[str] = []

    catalog_keys = [_key(entry) for entry in entries]
    duplicates = sorted({key for key in catalog_keys if catalog_keys.count(key) > 1})
    if duplicates:
        errors.append(f"元数据表里有重复的键：{duplicates}")

    schema_keys = [item.key for item in items]
    only_catalog = sorted(set(catalog_keys) - set(schema_keys))
    if only_catalog:
        errors.append(f"元数据表里有、登记表没有：{only_catalog}")

    env_owner: dict[str, str] = {}
    for entry in entries:
        env = str(entry.get("env") or "").strip()
        if not env:
            errors.append(f"{_key(entry)}: 缺少 env 名（播种与兜底都靠它）")
        elif env in env_owner:
            errors.append(f"{_key(entry)}: env {env} 与 {env_owner[env]} 撞名")
        else:
            env_owner[env] = _key(entry)

    by_key = {item.key: item for item in items}
    for entry in entries:
        item = by_key.get(_key(entry))
        if item is None:
            continue
        errors.extend(check_entry(entry, item))
    return errors


def _seed_temp_db(catalog_path: Path) -> None:
    """把指定 YAML 灌进一个临时库并把引擎指过去（注入坏数据 / 离线校验用）。"""
    import app.models  # noqa: F401 - 注册表
    from app.db.base import Base
    from app.db.database import SessionLocal, engine, init_engine
    from app.services import meta_catalog_seed

    url = f"sqlite:///{Path(tempfile.mkdtemp(prefix='catalog-validate-')) / 'catalog.sqlite3'}"
    init_engine(url)
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        meta_catalog_seed.seed_from_yaml(session, catalog_path, reset=True)


def main(argv: list[str] | None = None) -> int:
    import argparse  # noqa: PLC0415

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--catalog",
        type=Path,
        default=None,
        help="可选：先把这个目录 YAML 灌进临时库再校验（注入坏数据 / 不连真库时用）",
    )
    args = parser.parse_args(argv)

    if args.catalog is not None:
        if not args.catalog.is_file():
            print(f"找不到参数目录：{args.catalog}")
            return 1
        try:
            _seed_temp_db(args.catalog)
        except Exception as exc:  # noqa: BLE001 - 播种失败要给出可读原因
            print(f"参数目录灌库失败：{exc}")
            return 1

    _schema.invalidate()
    try:
        items = _schema.items()
    except _schema.SchemaError as exc:
        print(f"控制台登记表不可用（{exc}）")
        return 1

    entries = load_db_entries()
    if not entries:
        print("meta_catalog_console_entry 未播种：请先执行 docs/scene/parameter-catalog-seed.sql")
        return 1

    errors = check_consistency(entries, items)
    errors.extend(check_consumers(entries))
    if errors:
        print(f"元数据表与配置项登记表不一致（{len(errors)} 处）：")
        for error in errors:
            print(f"  - {error}")
        return 1

    print(f"元数据表与配置项登记表一致：{len(items)} 个配置项（{len(entries)} 条表记录）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
