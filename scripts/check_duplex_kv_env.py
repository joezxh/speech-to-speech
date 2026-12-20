#!/usr/bin/env python3
"""DuplexKit streaming-KV bridge environment self-check (W4).

Pure standard library on purpose: it must run on a bare machine without the
project virtualenv or any third-party package.

Checks
------
1. GET ``<bridge>/health`` and ``<bridge>/v1/duplex/profile`` (JSON over HTTP).
2. Native shim/library presence hints via ``DUPLEX_KV_SHIM_PATH`` and common
   library file names under that path and a local DuplexKit checkout.
3. Platform-specific runtime/build hints (Windows ROCm/HIP vs CPU, Linux CUDA).

Exit codes
----------
* ``0`` bridge health endpoint answered;
* ``2`` bridge unreachable / unhealthy;
* with ``--warn-only`` the script always exits ``0`` (useful in smoke scripts).

Usage
-----
    python scripts/check_duplex_kv_env.py
    python scripts/check_duplex_kv_env.py --bridge-url http://127.0.0.1:8080 --timeout 2
    python scripts/check_duplex_kv_env.py --warn-only
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import ProxyHandler, Request, build_opener

DEFAULT_BRIDGE_URL = os.environ.get("DUPLEX_KV_BRIDGE_URL", "http://127.0.0.1:8080")
DEFAULT_DUPLEXKIT_CHECKOUT = Path(r"d:/projects/llm-runtime/DuplexKit")
DEPLOY_DOC = "docs/streaming-kv-probe-deployment-CN.md"

# Native artifacts the Python bridge may shell/FFI into. Presence is advisory:
# the HTTP bridge can run on another host, so missing files are not fatal.
SHIM_FILE_NAMES = (
    "duplex.dll",
    "libduplex.so",
    "libduplex.dylib",
    "llama.dll",
    "libllama.so",
    "libllama.dylib",
    "mtmd.dll",
    "libmtmd.so",
    "libmtmd.dylib",
)

# Directory names skipped while walking a native checkout for libraries.
_WALK_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}


def _emit(level: str, message: str) -> None:
    print(f"[{level}] {message}")


def _get_json(url: str, timeout: float) -> tuple[int, Any]:
    """Return ``(http_status, parsed_body)``; network errors raise URLError."""

    host = (urlparse(url).hostname or "").lower().strip("[]")
    if host in {"127.0.0.1", "localhost", "::1"}:
        # Loopback must bypass any Windows registry/corporate proxy, otherwise
        # a refused local port can surface as a proxy 502 instead of refused.
        opener = build_opener(ProxyHandler({}))
    else:
        opener = build_opener()  # honor ambient/registry proxy for remote bridges
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "duplex-kv-env-check/1"})
    with opener.open(request, timeout=timeout) as response:
        status = getattr(response, "status", 200)
        raw = response.read().decode("utf-8", errors="replace")
    try:
        return status, json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        return status, {"raw": raw[:300]}


def check_bridge(base_url: str, timeout: float) -> bool:
    """Probe /health and /v1/duplex/profile. Return True when healthy."""

    base = base_url.rstrip("/")
    healthy = False

    health_url = f"{base}/health"
    try:
        status, body = _get_json(health_url, timeout)
        if 200 <= status < 300 and isinstance(body, dict):
            mode = body.get("mode")
            server_status = body.get("status")
            profile = body.get("profile") or body.get("profile_name")
            pos0 = body.get("pos0")
            _emit(
                "OK",
                f"GET {health_url} -> HTTP {status} "
                f"(status={server_status!r}, mode={mode!r}, profile={profile!r}, pos0={pos0})",
            )
            healthy = server_status in (None, "ok", "healthy")
        else:
            _emit("WARN", f"GET {health_url} -> unexpected HTTP {status}: {str(body)[:200]}")
    except HTTPError as exc:
        _emit("FAIL", f"GET {health_url} -> HTTP {exc.code} {exc.reason}")
    except (URLError, OSError, TimeoutError) as exc:
        _emit("FAIL", f"GET {health_url} unreachable: {type(exc).__name__}: {exc}")

    profile_url = f"{base}/v1/duplex/profile"
    try:
        status, body = _get_json(profile_url, timeout)
        if 200 <= status < 300 and isinstance(body, dict):
            name = body.get("name") or body.get("profile") or body.get("profile_name")
            keys = ", ".join(sorted(body.keys())[:12])
            _emit("OK", f"GET {profile_url} -> HTTP {status} (profile={name!r}; keys: {keys})")
        else:
            _emit("WARN", f"GET {profile_url} -> HTTP {status}: {str(body)[:200]}")
    except HTTPError as exc:
        _emit("WARN", f"GET {profile_url} -> HTTP {exc.code} {exc.reason}")
    except (URLError, OSError, TimeoutError) as exc:
        # Profile is secondary; only warn so /health remains authoritative.
        _emit("WARN", f"GET {profile_url} unavailable: {type(exc).__name__}: {exc}")

    if not healthy:
        _emit(
            "HINT",
            "启动 DuplexKit streaming_kv_server 后重试；确认 --bridge-url/端口与 server 一致。"
            f"部署与 GPU 运行时说明见 {DEPLOY_DOC}。",
        )
    return healthy


def _walk_find(root: Path, wanted: set[str]) -> list[Path]:
    found: list[Path] = []
    for current, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in _WALK_SKIP_DIRS and not d.startswith(".")]
        for file_name in files:
            if file_name in wanted:
                found.append(Path(current) / file_name)
                wanted.discard(file_name)
        if not wanted:
            break
    return found


def check_native_shims() -> list[Path]:
    """Advisory search for native DuplexKit/llama/mtmd libraries."""

    roots: list[Path] = []
    env_path = os.environ.get("DUPLEX_KV_SHIM_PATH")
    if env_path:
        candidate = Path(env_path).expanduser()
        if candidate.exists():
            roots.append(candidate)
        else:
            _emit("WARN", f"DUPLEX_KV_SHIM_PATH={env_path!r} 不存在（仅提示，不影响 HTTP bridge）。")
    if DEFAULT_DUPLEXKIT_CHECKOUT.exists() and DEFAULT_DUPLEXKIT_CHECKOUT not in roots:
        roots.append(DEFAULT_DUPLEXKIT_CHECKOUT)

    if not roots:
        _emit(
            "INFO",
            "未设置 DUPLEX_KV_SHIM_PATH，且未发现本机 DuplexKit 检出 "
            f"{DEFAULT_DUPLEXKIT_CHECKOUT}；跳过本地原生库探测（若 bridge 在其他主机运行可忽略）。",
        )
        return []

    found: list[Path] = []
    wanted = set(SHIM_FILE_NAMES)
    for root in roots:
        if root.is_file():
            _emit("OK", f"DUPLEX_KV_SHIM_PATH 指向文件: {root}")
            found.append(root)
            continue
        _emit("INFO", f"在 {root} 下查找原生库 {', '.join(sorted(wanted))} ...")
        try:
            found.extend(_walk_find(root, wanted))
        except OSError as exc:
            _emit("WARN", f"遍历 {root} 失败: {exc}")

    if found:
        for path in found:
            _emit("OK", f"发现原生库: {path}")
    else:
        _emit(
            "INFO",
            "未在上述路径找到 duplex/llama/mtmd 原生库；若 streaming_kv_server 已自带或部署在"
            "其他机器，可忽略。否则请按部署文档构建/放置 shim。",
        )
    return found


def print_platform_hints() -> None:
    system = platform.system()
    machine = platform.machine()
    _emit("INFO", f"平台: {system} {platform.release()} ({machine}); Python {platform.python_version()}")
    if system == "Windows":
        _emit(
            "HINT",
            "Windows + Blackwell/ROCm 场景需安装匹配的 AMD HIP/ROCm 运行时（如 amdhip64.dll）"
            "并使用对应构建；无 GPU 时使用 CPU 回退构建（速度仅适合功能验证）。"
            "Linux/CUDA 路径通常更省心。",
        )
    elif system == "Linux":
        _emit(
            "HINT",
            "Linux/CUDA：按 DuplexKit 说明构建含 CUDA 后端的 libduplex.so（以及 llama/mtmd 依赖），"
            "并确认 LD_LIBRARY_PATH 包含其目录；ROCm 主机改用 HIP 构建。",
        )
    elif system == "Darwin":
        _emit("HINT", "macOS：使用 Metal/Accelerate 构建的 .dylib；确认与 Python 同架构（arm64/x86_64）。")
    else:
        _emit("HINT", f"未知平台 {system}：参考 {DEPLOY_DOC} 准备原生运行时。")
    _emit("HINT", f"完整部署/联调步骤（含 streaming_kv_server 启动）见 {DEPLOY_DOC}。")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check DuplexKit streaming-KV bridge reachability and local native shims.",
    )
    parser.add_argument(
        "--bridge-url",
        default=DEFAULT_BRIDGE_URL,
        help=f"Bridge base URL (default: {DEFAULT_BRIDGE_URL}, env DUPLEX_KV_BRIDGE_URL).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=2.0,
        help="Per-request timeout in seconds (default: 2).",
    )
    parser.add_argument(
        "--warn-only",
        action="store_true",
        help="Always exit 0 even when the bridge is unreachable.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass

    args = parse_args(argv)
    _emit("INFO", f"DuplexKit KV environment check — bridge={args.bridge_url} timeout={args.timeout}s")
    reachable = check_bridge(args.bridge_url, args.timeout)
    check_native_shims()
    print_platform_hints()

    if args.warn_only:
        _emit("INFO", "--warn-only 已指定：无论 bridge 状态如何均返回 0。")
        return 0
    if reachable:
        _emit("OK", "环境自检通过：bridge /health 正常。")
        return 0
    _emit("FAIL", "环境自检未通过：bridge 不可达或 /health 异常（退出码 2）。")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
