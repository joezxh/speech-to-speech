"""Observability primitives for the streaming KV probe (W3).

Three independent, dependency-free pieces:

1. :func:`emit_kv_probe` — one machine-parseable line per event using the
   **same output channel** as ``TURN_LATENCY`` (stdlib ``logging`` at INFO with
   a fixed ``KV_PROBE `` prefix + compact JSON). The console log indexer scans
   ``pipeline-stdout.log`` for the prefix, so no second sink/port is opened.
2. :class:`RingBuffer` — thread-safe bounded in-memory event ring plus a
   process-level singleton (:func:`get_probe_ring`) backing ``/internal/kv-probe/state``.
3. :class:`ProbeBroker` — tiny non-blocking in-process pub/sub fan-out for the
   SSE/WS incremental streams (:func:`get_probe_broker`). A slow subscriber
   never blocks a probe/STT thread: its bounded queue drops the oldest event.

:func:`summarize` is a pure aggregation helper shared by the state endpoint.
"""

from __future__ import annotations

import json
import logging
import queue
import threading
import time
from collections import deque
from typing import Any, Callable, Deque

__all__ = [
    "KV_PROBE_MACHINE_PREFIX",
    "emit_kv_probe",
    "RingBuffer",
    "get_probe_ring",
    "reset_probe_ring",
    "ProbeBroker",
    "get_probe_broker",
    "reset_probe_broker",
    "summarize",
]

KV_PROBE_MACHINE_PREFIX = "KV_PROBE "

# Mirror ``turn_latency``: the machine twin is an INFO log record whose message
# body starts with the exact prefix. Root logging configuration (stdout →
# pipeline-stdout.log) is therefore identical for both machine streams.
logger = logging.getLogger("speech_to_speech.pipeline.kv_probe")


def emit_kv_probe(payload: dict[str, Any]) -> str:
    """Emit a single ``KV_PROBE `` machine line and return the encoded line.

    ``version`` (default ``1``) and ``ts`` (:func:`time.time` seconds) are
    stamped unless already present. The payload is serialized compactly with
    non-ASCII characters preserved (``ensure_ascii=False``) and non-JSON-native
    values stringified via ``default=str``.
    """
    record = dict(payload)
    record.setdefault("version", 1)
    record.setdefault("ts", time.time())
    line = KV_PROBE_MACHINE_PREFIX + json.dumps(
        record,
        ensure_ascii=False,
        separators=(",", ":"),
        default=str,
    )
    # Same call shape as the TURN_LATENCY machine twin: logger.info("%s", line).
    logger.info("%s", line)
    return line


class RingBuffer:
    """Thread-safe bounded FIFO of probe events (oldest evicted at capacity)."""

    def __init__(self, maxlen: int = 1000) -> None:
        if maxlen is None or int(maxlen) <= 0:
            raise ValueError("RingBuffer maxlen must be a positive integer")
        self._maxlen = int(maxlen)
        self._buf: Deque[dict[str, Any]] = deque(maxlen=self._maxlen)
        self._lock = threading.Lock()

    @property
    def maxlen(self) -> int:
        return self._maxlen

    def add(self, event: dict[str, Any]) -> None:
        with self._lock:
            self._buf.append(event)

    def resize(self, maxlen: int) -> None:
        """Replace the capacity while preserving the newest events."""
        maxlen = int(maxlen)
        if maxlen <= 0:
            raise ValueError("RingBuffer maxlen must be a positive integer")
        with self._lock:
            if maxlen == self._maxlen:
                return
            newest = list(self._buf)[-maxlen:]
            self._maxlen = maxlen
            self._buf = deque(newest, maxlen=maxlen)

    def events(
        self,
        limit: int | None = None,
        session_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return up to ``limit`` newest events (oldest→newest), optionally filtered."""
        with self._lock:
            items = list(self._buf)
        if session_id is not None:
            items = [ev for ev in items if ev.get("session_id") == session_id]
        if limit is not None and int(limit) >= 0:
            items = items[-int(limit):]
        return items

    def clear(self) -> None:
        with self._lock:
            self._buf.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._buf)


_ring_lock = threading.Lock()
_ring_singleton: RingBuffer | None = None


def get_probe_ring(size: int | None = None) -> RingBuffer:
    """Return the process-global probe ring, creating it on first use.

    ``size`` only applies to the initial creation; later calls ignore it (use
    :meth:`RingBuffer.resize` to change capacity).
    """
    global _ring_singleton
    with _ring_lock:
        if _ring_singleton is None:
            _ring_singleton = RingBuffer(size if size is not None else 1000)
        return _ring_singleton


def reset_probe_ring() -> None:
    """Test/teardown seam: drop the singleton."""
    global _ring_singleton
    with _ring_lock:
        _ring_singleton = None


class ProbeBroker:
    """In-process pub/sub with bounded subscriber queues (never blocks publish)."""

    def __init__(self, queue_maxlen: int = 200) -> None:
        self._queue_maxlen = int(queue_maxlen)
        self._subscribers: set[queue.Queue[dict[str, Any]]] = set()
        self._lock = threading.Lock()

    def subscribe(self) -> "queue.Queue[dict[str, Any]]":
        q: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=self._queue_maxlen)
        with self._lock:
            self._subscribers.add(q)
        return q

    def unsubscribe(self, q: "queue.Queue[dict[str, Any]]") -> None:
        with self._lock:
            self._subscribers.discard(q)

    @property
    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)

    def publish(self, event: dict[str, Any]) -> int:
        """Fan ``event`` out to every subscriber; drop-oldest on full queues.

        Returns the number of queues that accepted the event without a drop.
        Any per-subscriber failure is swallowed so publishing can never raise
        into the STT/probe hot path.
        """
        with self._lock:
            subscribers = list(self._subscribers)
        delivered = 0
        for q in subscribers:
            try:
                q.put_nowait(event)
                delivered += 1
            except queue.Full:
                try:
                    q.get_nowait()
                    q.put_nowait(event)
                except Exception:  # noqa: BLE001 - subscriber cleanup race
                    # If the replacement also fails, drop the event for this q.
                    pass
            except Exception:  # noqa: BLE001
                pass
        return delivered


_broker_lock = threading.Lock()
_broker_singleton: ProbeBroker | None = None


def get_probe_broker() -> ProbeBroker:
    global _broker_singleton
    with _broker_lock:
        if _broker_singleton is None:
            _broker_singleton = ProbeBroker()
        return _broker_singleton


def reset_probe_broker() -> None:
    """Test/teardown seam: drop the singleton."""
    global _broker_singleton
    with _broker_lock:
        _broker_singleton = None


def _percentile(sorted_values: list[float], percentile: float) -> float | None:
    if not sorted_values:
        return None
    if len(sorted_values) == 1:
        return round(float(sorted_values[0]), 3)
    rank = (len(sorted_values) - 1) * percentile
    low = int(rank)
    high = min(low + 1, len(sorted_values) - 1)
    frac = rank - low
    value = sorted_values[low] + (sorted_values[high] - sorted_values[low]) * frac
    return round(float(value), 3)


def summarize(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate probe events into the state-endpoint ``stats`` object.

    Returns ``count``, per-``event_type`` counts, cumulative LCP hit rate
    (``sum(kept) / sum(kept + tail)`` across events carrying an ``lcp``
    block), ``probe_ms`` p50/p95 (``None`` when there are no samples),
    ``error_count`` and the most recent non-null ``decision`` + probabilities.
    """
    by_type: dict[str, int] = {}
    kept_total = 0
    token_total = 0
    probe_ms_values: list[float] = []
    error_count = 0
    last_decision: str | None = None
    last_probabilities: dict[str, Any] | None = None

    for event in events:
        if not isinstance(event, dict):
            continue
        event_type = str(event.get("event_type") or event.get("type") or "unknown")
        by_type[event_type] = by_type.get(event_type, 0) + 1
        if event_type == "error" or event.get("type") == "error":
            error_count += 1

        lcp = event.get("lcp")
        if isinstance(lcp, dict):
            try:
                kept = int(lcp.get("kept_tokens") or 0)
                tail = int(lcp.get("tail_tokens") or 0)
            except (TypeError, ValueError):
                kept, tail = 0, 0
            kept_total += kept
            token_total += kept + tail

        probe_ms = event.get("probe_ms")
        if isinstance(probe_ms, (int, float)) and not isinstance(probe_ms, bool):
            probe_ms_values.append(float(probe_ms))

        decision = event.get("decision")
        if decision is not None:
            last_decision = str(decision)
            probs = event.get("probabilities")
            if isinstance(probs, dict):
                last_probabilities = probs

    probe_ms_values.sort()
    lcp_hit_rate = (kept_total / token_total) if token_total > 0 else None
    return {
        "count": len(events),
        "by_event_type": by_type,
        "lcp_hit_rate": round(lcp_hit_rate, 6) if lcp_hit_rate is not None else None,
        "lcp_kept_tokens": kept_total,
        "lcp_total_tokens": token_total,
        "probe_ms_count": len(probe_ms_values),
        "probe_ms_p50": _percentile(probe_ms_values, 0.50),
        "probe_ms_p95": _percentile(probe_ms_values, 0.95),
        "error_count": error_count,
        "last_decision": last_decision,
        "last_probabilities": last_probabilities,
    }
