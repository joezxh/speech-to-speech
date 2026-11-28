"""PyCharm 本地启动的日志落盘包装：把 pipeline 的 stdout/stderr 同步写入文件。

setup_logger() 只装 stderr 的 StreamHandler，PyCharm 运行配置不落盘，导致
agent 的 TURN_LATENCY 采集（S2S_AGENT_PIPELINE_LOG）读不到任何行。
本模块在移交 CLI 前把两个流 tee 到 S2S_PIPELINE_LOG 指定的文件，控制台输出保持不变。
"""

from __future__ import annotations

import os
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
    log_path = Path(os.environ.get("S2S_PIPELINE_LOG", "state/pipeline-stdout.log"))
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handle = log_path.open("a", encoding="utf-8", buffering=1)
    sys.stdout = _Tee(sys.stdout, handle)
    sys.stderr = _Tee(sys.stderr, handle)
    from speech_to_speech.cli import main as cli_main

    cli_main()


if __name__ == "__main__":
    main()
