from __future__ import annotations

import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401 - importing registers the tables on Base.metadata
from app.db.base import Base

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _meta_seed  # noqa: E402 - 依赖上面的 sys.path


# 会话开始时捕获的「真实」SessionLocal：用例可能把它 monkeypatch 到自己的 SQLite，
# 目录恢复必须写回原始库，否则后续用例读到空表（fail-closed → 503）。
_CANONICAL_SESSION = None


@pytest.fixture(scope="session", autouse=True)
def _metadata_once():
    """元数据只播种一次。

    全量目录 212 + 61 行逐用例重灌是 0.9s/例 × 1136 ≈ 17 分钟，是整套测试
    "看起来卡住" 的真正原因。目录在这里只在会话开始灌一次（根 conftest 已在
    导入期灌过，这里只兜底建表 + 失效缓存）；改目录的用例由下面的 fixture 在
    用例结束后单独恢复。
    """
    global _CANONICAL_SESSION
    from app.db.database import SessionLocal

    _CANONICAL_SESSION = SessionLocal
    _meta_seed.ensure_tables()
    _meta_seed.invalidate_caches()
    yield
    _meta_seed.invalidate_caches()


@pytest.fixture
def _restore_catalog_after():
    """用例结束时把目录恢复成默认播种材料（仅改过目录的用例依赖它）。"""
    yield
    session = _CANONICAL_SESSION() if _CANONICAL_SESSION is not None else None
    try:
        if _meta_seed.DEFAULT_CATALOG.is_file():
            _meta_seed.seed_catalog_from_yaml(_meta_seed.DEFAULT_CATALOG, session=session)
        else:
            _meta_seed.clear_catalog(session=session)
    finally:
        if session is not None:
            session.close()


@pytest.fixture
def seed_catalog(_restore_catalog_after):
    """把指定目录 YAML 灌进元数据表（替代旧的 param_catalog_path monkeypatch）。"""

    def _seed(path: Path | str) -> None:
        _meta_seed.seed_catalog_from_yaml(path)

    return _seed


@pytest.fixture
def clear_catalog(_restore_catalog_after):
    """清空元数据表 → 模拟「未播种」，读取应 fail-closed。"""

    def _clear() -> None:
        _meta_seed.clear_catalog()

    return _clear


@pytest.fixture
def seed_profile():
    """把盘上的配置档基底灌进 `cfg_profile_doc`（替代旧的 param_config_dir monkeypatch）。"""

    def _seed(profile: str, yaml_path: Path | str, env_path: Path | str | None = None) -> None:
        _meta_seed.seed_profile_doc(profile, yaml_path, env_path)

    return _seed


@pytest.fixture
def db_session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}", future=True)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, future=True)
    session = factory()
    try:
        yield session
    finally:
        session.close()
