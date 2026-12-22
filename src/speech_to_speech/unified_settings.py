"""统一配置访问层（2026-12-22 配置统一）。

唯一配置真源是仓库内的 ``config/local/prod.yaml``。本模块：

1. 在重型库（torch/transformers/huggingface_hub）导入前，把 yaml 中
   ``runtime.process_env`` 声明的第三方进程变量**投影写入** ``os.environ``
   （方向是 yaml -> 环境，仅供只认 import 期环境变量的第三方库使用，不是
   "从环境加载配置"）；
2. 加载并持有完整 yaml 文档（含 blocks/pipelines/runtime/integrations/evals/
   deployment 全部段落），向各子系统提供类型化读取；
3. 向各子系统提供类型化读取（`get_str` / `get_bool` / `get_int` / `get_float`），
   业务代码不再直接读 ``os.environ``，配置唯一真源是 prod.yaml。

设计约束：本模块只允许 import 标准库与 ``yaml``，**不得**间接 import torch 等重型
依赖，``scripts/pipeline_log_tee.py`` 在安装 tee 后、导入 ``speech_to_speech.cli``
之前就会调用 :func:`early_project_process_env`。
"""

from __future__ import annotations

import copy
import os
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Mapping

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SETTINGS_PATH = REPO_ROOT / "config" / "local" / "prod.yaml"

_LOCK = threading.RLock()
_STATE: "UnifiedSettings | None" = None

# 第三方库只在 import 期从 os.environ 读取的变量：yaml 路径 -> 环境变量名。
# 这些是仅存的、由本模块受控"写入" os.environ 的变量（不是读取配置源）。
PROCESS_ENV_PROJECTION: dict[str, str] = {
    "runtime.process_env.hf_hub_offline": "HF_HUB_OFFLINE",
    "runtime.process_env.transformers_offline": "TRANSFORMERS_OFFLINE",
    "runtime.process_env.tokenizers_parallelism": "TOKENIZERS_PARALLELISM",
    "runtime.process_env.pytorch_cuda_alloc_conf": "PYTORCH_CUDA_ALLOC_CONF",
}


def _deep_get(data: Any, dotted: str) -> Any:
    cur = data
    for part in dotted.split("."):
        if isinstance(cur, Mapping) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def _coerce_env_string(value: Any) -> str | None:
    """把 yaml 标量转成与历史 ``os.getenv`` 同构的字符串。"""
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


class UnifiedSettings:
    """prod.yaml 文档的只读视图 + 旧 env 名兼容解析。"""

    def __init__(self, data: dict[str, Any], path: Path | None = None):
        self._data = data
        self.path = path

    @property
    def raw(self) -> dict[str, Any]:
        return self._data

    def get(self, dotted: str, default: Any = None) -> Any:
        value = _deep_get(self._data, dotted)
        return default if value is None else value

    def section(self, dotted: str) -> dict[str, Any]:
        value = _deep_get(self._data, dotted)
        return dict(value) if isinstance(value, Mapping) else {}

    def get_str(self, dotted: str, default: str = "") -> str:
        value = self.get(dotted)
        return default if value is None else str(value)

    def get_int(self, dotted: str, default: int = 0) -> int:
        value = self.get(dotted)
        if value is None or value == "":
            return default
        return int(value)

    def get_float(self, dotted: str, default: float = 0.0) -> float:
        value = self.get(dotted)
        if value is None or value == "":
            return default
        return float(value)

    def get_bool(self, dotted: str, default: bool = False) -> bool:
        value = self.get(dotted)
        if value is None:
            return default
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return bool(value)
        return str(value).strip().lower() in {"1", "true", "yes", "on", "y"}


def load_settings(path: str | os.PathLike[str] | None = None) -> UnifiedSettings:
    target = Path(path) if path is not None else DEFAULT_SETTINGS_PATH
    with target.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ValueError(f"统一配置文件顶层必须是映射: {target}")
    return UnifiedSettings(data, target)


def init_settings(
    path: str | os.PathLike[str] | None = None,
    *,
    force: bool = False,
) -> UnifiedSettings:
    """初始化进程级单例。默认只初始化一次；``force=True`` 供测试切换文件。"""
    global _STATE
    with _LOCK:
        if _STATE is None or force:
            _STATE = load_settings(path)
        return _STATE


def get_settings() -> UnifiedSettings:
    """获取进程级设置；未初始化时按默认 prod.yaml 懒加载（不读环境变量）。"""
    global _STATE
    with _LOCK:
        if _STATE is None:
            _STATE = load_settings()
        return _STATE


def reset_settings() -> None:
    """清空单例（测试隔离用）。"""
    global _STATE
    with _LOCK:
        _STATE = None


def early_project_process_env(path: str | os.PathLike[str] | None = None) -> dict[str, str]:
    """在重型库 import 前，把 ``runtime.process_env`` 投影到 ``os.environ``。

    返回实际写入的 ``{环境变量名: 值}``。仅写入 yaml 显式提供的键；不删除进程里
    已有的其他环境变量（部署/CI 仍可能需要 PATH 等）。
    """
    settings = load_settings(path)
    projected: dict[str, str] = {}
    for yaml_path, env_name in PROCESS_ENV_PROJECTION.items():
        value = _deep_get(settings.raw, yaml_path)
        if value is None:
            continue
        text = _coerce_env_string(value)
        if text is None:
            continue
        os.environ[env_name] = text
        projected[env_name] = text
    return projected


def bootstrap_production_environment(
    path: str | os.PathLike[str] | None = None,
) -> UnifiedSettings:
    """prod 进程唯一引导入口：加载固定 prod.yaml → 初始化单例 → 投影第三方进程变量。

    必须在 ``speech_to_speech.cli``（间接 import torch/transformers）之前调用，
    以保证第三方库 import 期读取的变量（HF_HUB_OFFLINE 等）就位。``serve`` 零参
    启动与 ``scripts/pipeline_log_tee.py`` 都走这里；不再加载任何 prod.env 文件。
    """
    settings = init_settings(path or DEFAULT_SETTINGS_PATH, force=True)
    early_project_process_env(path)
    return settings


def use_settings(settings: UnifiedSettings) -> None:
    """直接放置单例（测试用内存设置）。"""
    global _STATE
    with _LOCK:
        _STATE = settings


def _deep_set(data: dict[str, Any], dotted: str, value: Any) -> None:
    parts = dotted.split(".")
    cur: dict[str, Any] = data
    for part in parts[:-1]:
        nxt = cur.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[part] = nxt
        cur = nxt
    cur[parts[-1]] = value


@contextmanager
def override_settings(overrides: Mapping[str, Any] | None = None, **kwargs: Any):
    """在临时副本上按点分路径覆盖配置（测试/一次性脚本用）。

    用法::

        with override_settings({"runtime.agent.machine_id": "test-mid"}):
            ...
        with override_settings(machine_id__dotted_ignored=...):  # 不支持双下划线
            ...
    """
    global _STATE
    with _LOCK:
        previous = _STATE
        if previous is not None:
            base = copy.deepcopy(previous.raw)
            base_path = previous.path
        else:
            loaded = load_settings()
            base = loaded.raw
            base_path = loaded.path
        merged = dict(overrides or {})
        merged.update(kwargs)
        for dotted, value in merged.items():
            _deep_set(base, dotted, value)
        _STATE = UnifiedSettings(base, base_path)
    try:
        yield _STATE
    finally:
        with _LOCK:
            _STATE = previous


