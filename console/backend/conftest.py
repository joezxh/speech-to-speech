"""Console backend test bootstrap.

The settings objects are module-level singletons read at import time, so the
env has to be in place before `app.config` is imported. Only the database is
redirected to a per-run temp file.

2026-12-17 起参数目录与配置档基底都只从数据库读（fail-closed），所以这里在导入
任何 app 模块之前先把播种材料（console 自有的
`app/seed_data/parameter-catalog.yaml`，由 sync_parameter_catalog.py 生成）灌进
测试库——否则 `app.main` 的导入链读已登记配置项时会直接抛「未播种」。
docs/scene 目录下的同名 parameter-catalog YAML 自 2026-12-22 起仅为参数文档，不参与测试播种。
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

_BACKEND = Path(__file__).resolve().parent
_REPO = _BACKEND.parent.parent

sys.path.insert(0, str(_BACKEND))
sys.path.insert(0, str(_BACKEND / "tests"))

_TMP = Path(tempfile.mkdtemp(prefix="s2s-console-tests-"))

# `app.main` builds one module-level app at import time and `mount_spa` refuses
# to boot without a dist (spec §10.2.3), so the import path needs a real dir.
_STATIC = _TMP / "static"
(_STATIC / "assets").mkdir(parents=True)
(_STATIC / "index.html").write_text("<!doctype html><div id=app></div>", encoding="utf-8")

os.environ.setdefault("STATIC_DIR", str(_STATIC))

os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-at-least-32-bytes")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{(_TMP / 'console.sqlite3').as_posix()}")
os.environ.setdefault("USAGE_DB_PATH", str(_TMP / "usage.sqlite3"))
os.environ.setdefault("PARAM_CONFIG_DIR", str(_REPO / "config"))
os.environ.setdefault("RESTART_MODE", "noop")
os.environ.setdefault("VENV_VERIFIER_MODE", "noop")

# 建表 + 播种默认参数目录（必须早于任何 app 模块导入）。
import _meta_seed  # noqa: E402 - 依赖上面的 env 与 sys.path

_meta_seed.bootstrap()
