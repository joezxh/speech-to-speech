"""Console integration: legacy module kept for the bind-failure signal only.

2026-12-22 起，console 已是独立外部进程（console/backend 单独部署），引擎不再
内嵌拉起 console：``--with-console`` / ``CONSOLE_AUTOSTART`` /
``runtime.console.*`` 全部移除。本模块仅保留 :class:`StartupError`，供
s2s_pipeline / configured_runtime 在 Realtime 端口绑定失败时抛出；其余拉起逻辑
（ConsoleOptions / load_console / attachment_for_*）已删除。
"""

from __future__ import annotations


class StartupError(RuntimeError):
    """The Realtime server never bound its port; callers exit with code 1."""
