"""Realtime metric-stream hub (M5 §6.3–6.4).

One ``PipelineMetricsHub`` per console process. For each engine instance it:

* opens the engine's ``GET /internal/metrics/stream`` (bearer
  ``S2S_INTERNAL_TOKEN``, ``Last-Event-ID`` resume),
* parses SSE wire frames (``hello``/``graph``/``turn``/``stats``/``gap``/``ping``),
* fans frames out to per-browser subscriber queues (backpressure drops ``stats``
  first, then oldest), and
* archives ``turn`` frames to ``pipeline_turn_event`` in batched inserts.

Everything engine-facing is injectable (``stream_opener``, ``session_factory``)
so the unit tests drive a fake httpx-like source against an in-memory DB without
a live engine. The defaults wire to the real console config + DB.

A feed is started lazily on the first browser subscriber and torn down when the
last one leaves; ``shutdown()`` (called from app lifespan) cancels all feeds.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from collections.abc import AsyncIterator, Callable
from typing import Any

from app.db.database import SessionLocal
from app.models import PipelineTurnEvent

logger = logging.getLogger(__name__)

BROWSER_QUEUE_MAXSIZE = 256
ARCHIVE_BATCH_SIZE = 50
RECONNECT_BASE_S = 1.0
RECONNECT_MAX_S = 30.0

# Frame types that may be dropped first when a browser queue is full.
_BACKPRESSURE_DROP_FIRST = {"stats"}

# Stream-opener contract: async function(instance_id, last_seq) -> async iter of
# SSE line strings (already decoded). None/empty -> no source configured.
StreamOpener = Callable[[str, int], AsyncIterator[str]]


def _default_base_url(instance_id: str) -> str | None:
    """Resolve an instance's engine base URL; fall back to the console default."""
    from app.config import console
    from app.repositories.instance_repository import InstanceRepository

    try:
        session = SessionLocal()
        try:
            row = InstanceRepository(session).get_by_instance_id(instance_id)
            if row and row.base_url:
                return row.base_url
        finally:
            session.close()
    except Exception:  # noqa: BLE001 — DB lookup failing must not break streaming
        logger.debug("base_url lookup failed for %s", instance_id, exc_info=True)
    return console.pipeline_base_url or None


async def _default_stream_opener(instance_id: str, last_seq: int) -> AsyncIterator[str]:
    import httpx

    base_url = _default_base_url(instance_id)
    token = os.environ.get("S2S_INTERNAL_TOKEN", "").strip()
    if not base_url:
        logger.info("metrics feed %s: no base_url resolved; staying offline", instance_id)
        return
    if not token:
        logger.info("metrics feed %s: S2S_INTERNAL_TOKEN not set; staying offline", instance_id)
        return
    url = f"{base_url.rstrip('/')}/internal/metrics/stream"
    headers: dict[str, str] = {"Authorization": f"Bearer {token}"}
    if last_seq:
        headers["Last-Event-ID"] = str(last_seq)
    timeout = httpx.Timeout(connect=10.0, read=90.0, write=10.0, pool=10.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream("GET", url, headers=headers) as resp:
            if resp.status_code >= 400:
                logger.warning("metrics stream %s -> HTTP %s", url, resp.status_code)
                return
            async for line in resp.aiter_lines():
                yield line


class _InstanceFeed:
    def __init__(self, instance_id: str) -> None:
        self.instance_id = instance_id
        self.subscribers: dict[int, asyncio.Queue] = {}
        self.task: asyncio.Task | None = None
        self.stop = asyncio.Event()
        self.last_seq = 0
        self.archive_buffer: list[dict[str, Any]] = []
        self.next_sid = 0


class PipelineMetricsHub:
    def __init__(
        self,
        *,
        stream_opener: StreamOpener | None = None,
        session_factory: Callable[[], Any] | None = None,
    ) -> None:
        self._opener: StreamOpener = stream_opener or _default_stream_opener
        self._session_factory = session_factory or SessionLocal
        self._feeds: dict[str, _InstanceFeed] = {}
        self._lock = asyncio.Lock()

    # ── browser subscription ──────────────────────────────────────────────
    async def subscribe(self, instance_id: str) -> tuple[asyncio.Queue, int]:
        """Return (queue, sid) for a browser; feed starts lazily."""
        async with self._lock:
            feed = self._feeds.get(instance_id)
            if feed is None:
                feed = _InstanceFeed(instance_id)
                self._feeds[instance_id] = feed
            sid = feed.next_sid
            feed.next_sid += 1
            queue: asyncio.Queue = asyncio.Queue(maxsize=BROWSER_QUEUE_MAXSIZE)
            feed.subscribers[sid] = queue
            if feed.task is None or feed.task.done():
                feed.stop = asyncio.Event()
                feed.task = asyncio.create_task(self._run_feed(feed))
        return queue, sid

    async def unsubscribe(self, instance_id: str, sid: int) -> None:
        async with self._lock:
            feed = self._feeds.get(instance_id)
            if feed is None:
                return
            feed.subscribers.pop(sid, None)
            if not feed.subscribers:
                feed.stop.set()
                task = feed.task
                self._feeds.pop(instance_id, None)
                if task is not None and not task.done():
                    task.cancel()
                    try:
                        await task
                    except (asyncio.CancelledError, Exception):  # noqa: BLE001
                        pass

    async def shutdown(self) -> None:
        async with self._lock:
            feeds = list(self._feeds.values())
            self._feeds.clear()
        for feed in feeds:
            feed.stop.set()
            task = feed.task
            if task is not None and not task.done():
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):  # noqa: BLE001
                    pass

    # ── feed loop ─────────────────────────────────────────────────────────
    async def _run_feed(self, feed: _InstanceFeed) -> None:
        backoff = RECONNECT_BASE_S
        try:
            while not feed.stop.is_set():
                try:
                    async for frame in self._parse_sse(self._opener(feed.instance_id, feed.last_seq)):
                        if feed.stop.is_set():
                            break
                        self._dispatch(feed, frame)
                        if len(feed.archive_buffer) >= ARCHIVE_BATCH_SIZE:
                            await self._flush_archive(feed)
                    # clean end-of-stream (engine closed) — reconnect unless stopping
                    await self._flush_archive(feed)
                    if feed.stop.is_set() or not feed.subscribers:
                        break
                    backoff = RECONNECT_BASE_S
                except asyncio.CancelledError:
                    raise
                except Exception:  # noqa: BLE001 — any stream failure -> reconnect
                    logger.warning("metrics feed %s disconnected; reconnecting",
                                   feed.instance_id, exc_info=True)
                    await self._flush_archive(feed)
                if feed.stop.is_set() or not feed.subscribers:
                    break
                await self._sleep_backoff(backoff, feed.stop)
                backoff = min(backoff * 2, RECONNECT_MAX_S)
        finally:
            await self._flush_archive(feed)
            feed.task = None

    @staticmethod
    async def _sleep_backoff(seconds: float, stop: asyncio.Event) -> None:
        try:
            await asyncio.wait_for(stop.wait(), timeout=seconds)
        except asyncio.TimeoutError:
            pass

    # ── SSE parsing ───────────────────────────────────────────────────────
    @staticmethod
    async def _parse_sse(lines: AsyncIterator[str]) -> AsyncIterator[dict[str, Any]]:
        event_type = "message"
        data_buf: list[str] = []
        seq: int | None = None
        async for raw in lines:
            line = raw.rstrip("\r")
            if line == "":
                if data_buf:
                    payload = "\n".join(data_buf)
                    try:
                        frame = json.loads(payload)
                    except json.JSONDecodeError:
                        frame = None
                    if isinstance(frame, dict):
                        frame.setdefault("type", event_type)
                        if seq is not None:
                            frame["seq"] = seq
                        yield frame
                event_type = "message"
                data_buf = []
                seq = None
                continue
            if line.startswith(":"):
                continue  # keepalive comment
            if line.startswith("event:"):
                event_type = line[len("event:"):].strip() or "message"
            elif line.startswith("data:"):
                data_buf.append(line[len("data:"):].lstrip(" "))
            elif line.startswith("id:"):
                raw_id = line[len("id:"):].strip()
                try:
                    seq = int(raw_id)
                except ValueError:
                    seq = None

    # ── dispatch / fan-out ────────────────────────────────────────────────
    def _dispatch(self, feed: _InstanceFeed, frame: dict[str, Any]) -> None:
        seq = frame.get("seq")
        if isinstance(seq, int):
            feed.last_seq = max(feed.last_seq, seq)
        if frame.get("type") == "turn":
            feed.archive_buffer.append(frame)
        for queue in list(feed.subscribers.values()):
            self._enqueue(queue, frame)

    @staticmethod
    def _enqueue(queue: asyncio.Queue, frame: dict[str, Any]) -> None:
        try:
            queue.put_nowait(frame)
            return
        except asyncio.QueueFull:
            pass
        # Backpressure: drop low-value stats frames first, otherwise evict the
        # oldest frame to make room for this higher-value one.
        if frame.get("type") in _BACKPRESSURE_DROP_FIRST:
            return
        try:
            queue.get_nowait()
        except asyncio.QueueEmpty:
            return
        try:
            queue.put_nowait(frame)
        except asyncio.QueueFull:
            pass

    # ── archive ───────────────────────────────────────────────────────────
    async def _flush_archive(self, feed: _InstanceFeed) -> None:
        if not feed.archive_buffer:
            return
        batch = feed.archive_buffer
        feed.archive_buffer = []
        await asyncio.to_thread(self._archive_batch_sync, feed.instance_id, batch)

    def _archive_batch_sync(self, instance_id: str, frames: list[dict[str, Any]]) -> None:
        session = self._session_factory()
        try:
            rows = [self._to_row(instance_id, f) for f in frames if f.get("type") == "turn"]
            rows = [r for r in rows if r is not None]
            if rows:
                session.add_all(rows)
                session.commit()
        except Exception:  # noqa: BLE001 — archival must not crash the feed loop
            session.rollback()
            logger.exception("archive turn frames failed for %s (%d rows)",
                             instance_id, len(frames))
        finally:
            session.close()

    @staticmethod
    def _to_row(instance_id: str, frame: dict[str, Any]) -> PipelineTurnEvent | None:
        kind = frame.get("kind")
        if not isinstance(kind, str) or not kind:
            return None
        detail = frame.get("detail")
        return PipelineTurnEvent(
            instance_id=instance_id,
            conn_id=str(frame.get("conn_id") or ""),
            unit=frame.get("unit"),
            seq=int(frame.get("seq") or 0),
            ts_mono_ms=frame.get("ts_mono_ms"),
            ts_wall_ms=frame.get("ts_wall_ms"),
            turn_id=frame.get("turn_id"),
            rev=frame.get("rev"),
            node_id=frame.get("node_id"),
            response_key=frame.get("response_key"),
            kind=kind,
            reason=frame.get("reason"),
            detail=detail if isinstance(detail, dict) else None,
        )


_hub: PipelineMetricsHub | None = None


def get_hub() -> PipelineMetricsHub:
    global _hub
    if _hub is None:
        _hub = PipelineMetricsHub()
    return _hub


def set_hub_for_testing(hub: PipelineMetricsHub | None) -> None:
    """Override the process hub (tests only). Pass None to restore default."""
    global _hub
    _hub = hub
