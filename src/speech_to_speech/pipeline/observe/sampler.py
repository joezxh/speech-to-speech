"""Process-level 1 Hz sampler + handler snapshot collector (spec §6.1).

The ``Sampler`` owns a single background daemon thread that, once per second,
calls a *collector* callable to produce a stats payload and publishes it on the
bus as a ``stats`` frame (timestamped by the shared clock). The collector is
injected so the sampler core is pure and unit-testable with fakes; the real
``collect_pool_stats`` reads each unit's handlers without importing heavy
engine modules (the live ``pool`` is passed in at wiring time).

Concurrency model (§6.1): the sampler only *reads* handler fields written by
the handler thread (``node_id``, ``queue_in``/``queue_out`` sizes, the
``TimingRing`` snapshot, the ``node_error_count``/``drop_stale_count``
counters). Python int/attr reads are atomic under the GIL, so there is no lock
contention with the hot path — the sampler never blocks a handler.
"""

from __future__ import annotations

import logging
import threading
from typing import Any, Callable, Sequence

from .clock import ClockAnchor
from .mirror import MetricBus

logger = logging.getLogger(__name__)

StatsCollector = Callable[[], dict[str, Any] | None]


def _safe_qsize(q: Any) -> int:
    """``Queue.qsize()`` guarded for platforms that don't implement it."""
    if q is None:
        return 0
    try:
        return int(q.qsize())
    except (NotImplementedError, AttributeError):
        return 0


def _to_s(v: Any) -> float | None:
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _handler_snapshot(handler: Any) -> dict[str, Any] | None:
    """Build one node's stats entry from a live handler (getattr-guarded)."""
    node_id = getattr(handler, "node_id", None)
    if not node_id:
        return None
    timings = getattr(handler, "timings", None)
    snap = timings.snapshot() if timings is not None else []
    n = len(snap) if isinstance(snap, (list, tuple)) else 0
    return {
        "id": node_id,
        "q_in": _safe_qsize(getattr(handler, "queue_in", None)),
        "q_out": _safe_qsize(getattr(handler, "queue_out", None)),
        "last_s": _to_s(timings.last()) if timings is not None else None,
        "p50_s": _to_s(timings.p50()) if timings is not None else None,
        "p95_s": _to_s(timings.p95()) if timings is not None else None,
        "n": n,
        "err": int(getattr(handler, "node_error_count", 0)),
        "drops": int(getattr(handler, "drop_stale_count", 0)),
        "state": "degraded" if getattr(handler, "degraded", False) else "running",
    }


def collect_pool_stats(pool: Sequence[Any]) -> dict[str, Any]:
    """Collector for the live pool: one unit-stats entry per pool unit.

    Mirrors the access pattern in ``spec/introspection._runtime_index``: each
    unit exposes ``handlers`` (a list), and each handler exposes the M0
    observation attributes. Handlers without a ``node_id`` are skipped so the
    frame degrades gracefully on legacy builds.
    """
    units: list[dict[str, Any]] = []
    for unit_index, unit in enumerate(pool or []):
        nodes: list[dict[str, Any]] = []
        for handler in getattr(unit, "handlers", []) or []:
            snap = _handler_snapshot(handler)
            if snap is not None:
                nodes.append(snap)
        unit_state = (
            "degraded" if any(n["state"] == "degraded" for n in nodes) else "running"
        )
        units.append({"unit": unit_index, "nodes": nodes, "state": unit_state})
    overall = (
        "degraded" if any(u["state"] == "degraded" for u in units) else "running"
    )
    return {"type": "stats", "units": units, "state": overall}


class Sampler:
    """Background thread that emits one ``stats`` frame per interval."""

    def __init__(
        self,
        bus: MetricBus,
        collector: StatsCollector,
        *,
        interval_s: float = 1.0,
        clock: ClockAnchor | None = None,
        thread_name: str = "s2s-metrics-sampler",
    ) -> None:
        self._bus = bus
        self._collector = collector
        self._interval = float(interval_s)
        self._clock = clock or ClockAnchor()
        self._thread_name = thread_name
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def clock(self) -> ClockAnchor:
        return self._clock

    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name=self._thread_name, daemon=True
        )
        self._thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                payload = self._collector()
                if payload is not None:
                    mono_ms, wall_ms = self._clock.now()
                    frame = dict(payload)
                    frame.setdefault("type", "stats")
                    frame["ts_mono_ms"] = mono_ms
                    frame["ts_wall_ms"] = wall_ms
                    self._bus.emit(frame, category="stats")
            except Exception:  # noqa: BLE001 — sampler must not die on a bad tick
                logger.warning("metrics sampler tick failed", exc_info=True)
            self._stop.wait(self._interval)
