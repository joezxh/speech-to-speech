"""W6's indexer: `pipeline-stdout.log` → `ops_kv_probe_event`, every 5 s.

完全复制 `ops_turn_latency_indexer` 的游标范式：

* 游标是 `{inode, offset}`：日志轮转后文件名不变、行号重写，inode 变化是
  唯一可靠的「这是另一个文件」信号；
* 每 tick 上限 2000 行，超出部分顺延到下一 tick（不丢）；
* 一行坏 JSON / 一个坏字段只计数，不致命——索引器恰好在 pipeline 崩溃、
  日志出现半行写入时最不能停；
* 前缀精确定位 `KV_PROBE `（先 `find` 子串再截 JSON），因此行首允许带
  日志时间戳/其他前缀。

与 turn-latency 的差异：KV probe 是本机调试观测，不存在 agent 远端上报通道，
因此没有「agent 通道生效后让位」逻辑；每个 KV_PROBE 行都是独立事件，只追加，
不做 upsert。
"""

from __future__ import annotations

import asyncio
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from loguru import logger
from sqlalchemy.orm import Session

from app.config import console as console_settings
from app.repositories import ops_kv_probe_event_repository as repo

CURSOR_FILE = "kv_probe.cursor.json"
INTERVAL_S = 5.0
MAX_LINES_PER_TICK = 2000
TARGET = "pipeline-stdout.log"
PREFIX = "KV_PROBE "

_LINE_TS = re.compile(
    r"^\[?(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?)"
)


def _resolve_target(log_dir: str | Path) -> Path:
    configured = str(getattr(console_settings, "pipeline_log", "") or "").strip()
    return Path(configured) if configured else Path(log_dir) / TARGET


def _parse_ts(value: str) -> datetime | None:
    text = value.strip()
    if not text:
        return None
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text.replace(",", "."))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _as_int(value: Any, default: int | None = None) -> int | None:
    if value is None or value == "":
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return default


def _as_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _payload_ts(payload: dict[str, Any]) -> datetime | None:
    """事件时间优先取 payload 内的 ts/timestamp（ISO 串或 epoch 秒/毫秒）。"""
    raw = payload.get("ts", payload.get("timestamp"))
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, (int, float)):
        number = float(raw)
        if number > 1e12:  # epoch milliseconds
            number /= 1000.0
        try:
            return datetime.fromtimestamp(number, UTC)
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(raw, str):
        return _parse_ts(raw)
    return None


def _confidence(payload: dict[str, Any], decision: Any) -> float | None:
    """显式 `confidence` 优先；否则取引擎 `probabilities[decision]`。

    W3 引擎事件没有独立 confidence 标量，只有 W/B/S/I 概率 dict；把当前
    决策对应的概率扁平化到列里，完整 dict 仍保留在 payload。
    """
    explicit = _as_float(payload.get("confidence"))
    if explicit is not None:
        return explicit
    probabilities = payload.get("probabilities")
    if decision is not None and isinstance(probabilities, dict):
        return _as_float(probabilities.get(str(decision)))
    return None


def parse_line(text: str, logged_at: datetime, raw_offset: int) -> dict | None:
    """Bad JSON or a non-object payload → `None` (counted, never fatal).

    字段缺失一律给 None/默认值；完整 dict 存入 `payload`。同时兼容两种形状：
    计划 W6 的扁平键（lcp_kept 等）与 W3 引擎真实事件的嵌套 `lcp` 块
    （`lcp.kept_tokens/tail_tokens/version/n_reused/n_decoded`，见
    pipeline/kv_probe_manager.py `_emit_event`）。`raw_offset` 当前不落列
    （表无此列），保留参数与 turn-latency 同构，便于后续排查游标。
    """
    index = text.find(PREFIX)
    if index == -1:
        return None
    try:
        payload = json.loads(text[index + len(PREFIX) :])
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None

    event_ts = _payload_ts(payload) or logged_at
    decision = payload.get("decision")
    lcp = payload.get("lcp")
    lcp_block = lcp if isinstance(lcp, dict) else {}

    def _pick(flat_key: str, *nested_keys: str) -> Any:
        if payload.get(flat_key) is not None:
            return payload.get(flat_key)
        for key in nested_keys:
            if lcp_block.get(key) is not None:
                return lcp_block.get(key)
        return None

    return {
        "ts": event_ts,
        "session_id": str(payload.get("session_id") or payload.get("sessionId") or "default"),
        "turn_id": payload.get("turn_id") or payload.get("turnId"),
        "event_type": str(payload.get("event_type") or payload.get("type") or "unknown"),
        "source": str(payload.get("source") or "engine"),
        "version": _as_int(payload.get("version"), default=1) or 1,
        "lcp_version": _as_int(_pick("lcp_version", "version")),
        "lcp_kept": _as_int(_pick("lcp_kept", "kept_tokens", "kept")),
        "lcp_tail": _as_int(_pick("lcp_tail", "tail_tokens", "tail")),
        "n_reused": _as_int(_pick("n_reused", "n_reused")),
        "n_decoded": _as_int(_pick("n_decoded", "n_decoded")),
        "probe_ms": _as_float(payload.get("probe_ms")),
        "decision": str(decision) if decision is not None else None,
        "confidence": _confidence(payload, decision),
        "payload": payload,
    }


def _cursor_path(data_dir: str | Path) -> Path:
    return Path(data_dir) / CURSOR_FILE


def _read_cursor(path: Path) -> dict[str, int] | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    try:
        return {"inode": int(payload["inode"]), "offset": int(payload["offset"])}
    except (KeyError, TypeError, ValueError):
        return None


def _write_cursor(path: Path, inode: int, offset: int) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"inode": inode, "offset": offset}), encoding="utf-8")
    except OSError as exc:
        # 下一 tick 从旧 offset 重读；重复插入由事件表容忍（每行有独立 id），
        # 但索引器不能因为游标不可写而崩溃。
        logger.warning("kv probe cursor is not writable: {}", exc)


def _split(raw: bytes, start: int, limit: int) -> tuple[list[tuple[int, str]], int]:
    """Whole lines only: a half-written line waits for the next tick."""
    lines: list[tuple[int, str]] = []
    position = 0
    offset = start
    while len(lines) < limit:
        newline = raw.find(b"\n", position)
        if newline == -1:
            break
        chunk = raw[position:newline]
        lines.append((offset, chunk.decode("utf-8", "replace").rstrip("\r")))
        position = newline + 1
        offset = start + position
    return lines, offset


def ingest_once(
    session: Session,
    *,
    log_dir: str | Path,
    data_dir: str | Path,
    limit: int = MAX_LINES_PER_TICK,
    target: str | Path | None = None,
) -> dict[str, Any]:
    """One tick. Returns counters shaped like the turn-latency indexer's."""
    target = Path(target) if target is not None else Path(log_dir) / TARGET
    if not target.is_file():
        return {"ingested": 0, "skipped": 0, "reset": False, "offset": 0, "missing": True}

    stat = target.stat()
    inode = int(getattr(stat, "st_ino", 0))
    cursor_path = _cursor_path(data_dir)
    cursor = _read_cursor(cursor_path)

    start = 0
    reset = False
    if cursor is not None:
        if cursor["inode"] == inode and cursor["offset"] <= int(stat.st_size):
            start = cursor["offset"]
        else:
            reset = True

    with target.open("rb") as handle:
        handle.seek(start)
        raw = handle.read()

    lines, offset = _split(raw, start, limit)
    fallback = datetime.fromtimestamp(stat.st_mtime, UTC)

    rows: list[dict[str, Any]] = []
    skipped = 0
    for _line_offset, text in lines:
        if PREFIX not in text:
            continue  # 人类可读行保持人类可读
        match = _LINE_TS.match(text)
        logged_at = _parse_ts(match.group(1)) if match else None
        try:
            row = parse_line(text, logged_at or fallback, _line_offset)
        except Exception:  # noqa: BLE001 - 任何意外坏字段都只跳过该行
            row = None
        if row is None:
            skipped += 1
            continue
        rows.append(row)

    repo.add_many(session, rows)
    _write_cursor(cursor_path, inode, offset)
    return {
        "ingested": len(rows),
        "skipped": skipped,
        "reset": reset,
        "offset": offset,
        "missing": False,
    }


def _tick() -> None:
    from app.db.database import SessionLocal  # noqa: PLC0415 - avoid an import cycle

    session = SessionLocal()
    try:
        ingest_once(
            session,
            log_dir=console_settings.log_dir,
            data_dir=console_settings.data_dir,
            target=_resolve_target(console_settings.log_dir),
        )
    finally:
        session.close()


async def run_forever() -> None:
    """Started and cancelled by `main.lifespan`; same lifecycle as turn-latency.

    第一次 tick 刻意等一个间隔：pipeline 启动后数秒才会写第一条 KV_PROBE，
    启动窗口内的 tick 只会和操作员打开面板的请求竞争。
    """
    while True:
        await asyncio.sleep(INTERVAL_S)
        try:
            await asyncio.to_thread(_tick)
        except Exception as exc:  # noqa: BLE001 - one bad tick must not stop the index
            logger.warning("kv probe indexer tick failed: {}", exc)