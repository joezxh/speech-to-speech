"""测试用元数据播种工具（参数唯一来源 DB 化后，目录与配置档基底都要先进库）。

运行时不再读 `parameter-catalog.yaml` / `config/<profile>.yaml`，所以测试必须
把这两类**播种材料**灌进库：

- `seed_catalog_from_yaml` → `meta_catalog_entry` / `meta_catalog_console_entry`
  （复用 app 层的 `meta_catalog_seed`，与运维/CI 脚本同一套口径）
- `seed_profile_doc` → `cfg_profile_doc`

默认播种材料是 console 自有的 `app/seed_data/parameter-catalog.yaml`（由
`scripts/sync_parameter_catalog.py` 从代码反射生成的平台 schema 种子）；需要小目录的
用例改用 `tests/fixtures/parameter-catalog.min.yaml`。

注意：docs/scene 目录下的同名 parameter-catalog YAML 自 2026-12-22 起仅是参数说明文档，
任何程序（含本测试播种器）都不得读取它。
"""

from __future__ import annotations

from pathlib import Path

import yaml

_BACKEND = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = _BACKEND / "app" / "seed_data" / "parameter-catalog.yaml"


def _session():
    from app.db.database import SessionLocal

    return SessionLocal()


def ensure_tables() -> None:
    """在 SessionLocal 指向的库上建表（测试库是空的）。"""
    import app.models  # noqa: F401 - 注册全部表到 Base.metadata
    from app.db.base import Base
    from app.db.database import engine

    Base.metadata.create_all(engine)


def invalidate_caches() -> None:
    from app.services.meta_catalog_seed import invalidate_caches as _invalidate

    _invalidate()


def clear_catalog(session=None) -> None:
    """清空两张元数据表（模拟「未播种」→ fail-closed）。"""
    from app.models.cfg_config import CfgConfig
    from app.services import meta_catalog_seed

    own = session is None
    session = session or _session()
    try:
        meta_catalog_seed.clear(session)
        session.commit()
    finally:
        if own:
            session.close()
    meta_catalog_seed.invalidate_caches()


def seed_catalog_from_yaml(path: Path | str, session=None) -> None:
    """把目录 YAML 的两个段灌进两张元数据表（先清空，保证用例之间互不串味）。"""
    from app.models.cfg_config import CfgConfig
    from app.services import meta_catalog_seed

    own = session is None
    session = session or _session()
    try:
        meta_catalog_seed.seed_from_yaml(session, path, reset=True)
    finally:
        if own:
            session.close()


def seed_profile_doc(
    profile: str,
    yaml_path: Path | str,
    env_path: Path | str | None = None,
    session=None,
) -> None:
    """把盘上的配置档基底（YAML + 可选 .env）灌进 `cfg_profile_baseline`。"""
    from app.models.cfg_profile_doc import CfgProfileBaseline
    from app.services.renderer_service import parse_env

    yaml_path = Path(yaml_path)
    document = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
    if not isinstance(document, dict):
        raise ValueError(f"{yaml_path} 顶层不是映射")
    env: dict[str, str] = {}
    if env_path is not None and Path(env_path).is_file():
        env = parse_env(Path(env_path).read_text(encoding="utf-8"))

    own = session is None
    session = session or _session()
    try:
        row = session.get(CfgProfileBaseline, profile)
        if row is None:
            row = CfgProfileBaseline(profile=profile)
            session.add(row)
        row.document = document
        row.env = env
        row.source = yaml_path.as_posix()
        session.commit()
    finally:
        if own:
            session.close()


def clear_profile_docs(session=None) -> None:
    from app.models.cfg_profile_doc import CfgProfileBaseline

    own = session is None
    session = session or _session()
    try:
        session.query(CfgProfileBaseline).delete()
        session.commit()
    finally:
        if own:
            session.close()


def bootstrap() -> None:
    """根 conftest 在导入任何 app 模块之前调用：建表 + 播种默认目录。

    `app.main` 的导入链会在模块级读已登记的控制台配置项，未播种时 `_schema` 是
    fail-closed 的，导入会直接炸——所以播种必须发生在 conftest 导入期。
    """
    ensure_tables()
    if DEFAULT_CATALOG.is_file():
        seed_catalog_from_yaml(DEFAULT_CATALOG)
