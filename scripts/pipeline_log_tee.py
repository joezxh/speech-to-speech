"""PyCharm 本地启动的日志落盘包装：把 pipeline 的 stdout/stderr 同步写入文件。

setup_logger() 只装 stderr 的 StreamHandler，PyCharm 运行配置不落盘，导致
agent 的 TURN_LATENCY 采集读不到任何行。本模块在移交 CLI 前把两个流 tee 到
``config/local/prod.yaml`` 的 ``runtime.agent.pipeline_log`` 指定的文件
（默认 ``state/pipeline-stdout.log``），控制台输出保持不变。

2026-12-22 配置统一后，本包装是本机 prod 链路的**唯一零业务参数入口**：

1. ``bootstrap_production_environment()`` 加载固定 ``config/local/prod.yaml``，
   在导入 ``speech_to_speech.cli``（会间接 import torch/transformers）之前把
   第三方 import 期变量与全部旧 ``S2S_*``/``LIVEKIT_*`` 等变量受控投影到
   ``os.environ``（方向 yaml -> env，仅为兼容既有读取侧，不再加载任何
   prod.env，也不接受外部环境覆盖已登记键）；
2. 把裸 ``serve`` 归一化为固定的文件模式
   ``serve -f <repo>/config/local/prod.yaml --name prod``，因此 PyCharm/命令行
   只需传 ``serve``，不再需要 ``--with-agent`` / ``--with-livekitworker`` 或
   ``-f`` 等业务参数（agent/worker 开关与全部参数都在 prod.yaml 内）。
"""

from __future__ import annotations

import sys
from pathlib import Path


class _Tee:
    def __init__(self, *streams: object) -> None:
        self._streams = streams

    def write(self, data: str) -> int:
        for stream in self._streams:
            try:
                stream.write(data)
            except Exception:
                pass
        return len(data)

    def flush(self) -> None:
        for stream in self._streams:
            try:
                stream.flush()
            except Exception:
                pass

    def isatty(self) -> bool:
        return False

    def fileno(self) -> int:
        for stream in self._streams:
            try:
                return stream.fileno()
            except Exception:
                continue
        return -1


def main() -> None:
    # 该 import 只依赖 stdlib + PyYAML，不会拉起 torch。bootstrap 必须先于
    # speech_to_speech.cli（其模块级 import 会间接拉入 torch/transformers）。
    from speech_to_speech.unified_settings import (
        DEFAULT_SETTINGS_PATH,
        bootstrap_production_environment,
    )

    settings = bootstrap_production_environment()
    log_path = Path(settings.get_str("runtime.agent.pipeline_log", "state/pipeline-stdout.log"))
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handle = log_path.open("a", encoding="utf-8", buffering=1)
    sys.stdout = _Tee(sys.stdout, handle)
    sys.stderr = _Tee(sys.stderr, handle)

    # 本机 prod 零业务参数入口：`serve`（可带或不带额外参数）统一归一化为固定
    # prod.yaml 文件模式。容器/compose 等其它 profile 不经过本包装，仍保留各自
    # 显式 `serve -f ...` 与环境变量机制（见计划 D-1）。
    raw_args = sys.argv[1:]
    if not raw_args or raw_args[0] == "serve":
        sys.argv = [
            sys.argv[0],
            "serve",
            "-f",
            str(DEFAULT_SETTINGS_PATH),
            "--name",
            "prod",
        ]

    from speech_to_speech.cli import main as cli_main

    cli_main()


if __name__ == "__main__":
    main()
