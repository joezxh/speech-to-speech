"""Monotonic <-> wall-clock anchor for SSE frame timestamps (spec §6.2 / §6.4).

Engine latencies are measured with ``time.perf_counter()`` — a process-internal
monotonic clock — while the console clip timeline uses wall time. The SSE
protocol (§6.2) stamps every frame with both ``ts_mono_ms`` and ``ts_wall_ms``
so the frontend can align the event axis to the clip playback axis (§6.4) and
so ``Last-Event-ID`` replay can reconstruct ordering across reconnects.

``ClockAnchor`` records the two origins together at construction and derives
``wall = anchor_wall + mono_offset`` on every ``now()`` call, which keeps the
two readings mutually consistent for alignment (the alternative of calling
``time.time()`` independently would drift by NTP adjustments mid-session).
"""

from __future__ import annotations

import time


class ClockAnchor:
    """Pairs a monotonic origin with a wall-clock origin (ms since epoch)."""

    def __init__(self) -> None:
        self._t0_mono = time.perf_counter()
        self._t0_wall_ms = int(time.time() * 1000)

    @property
    def t0_wall_ms(self) -> int:
        return self._t0_wall_ms

    def now(self) -> tuple[int, int]:
        """Return ``(ts_mono_ms, ts_wall_ms)`` for the current instant."""
        mono_ms = int((time.perf_counter() - self._t0_mono) * 1000)
        wall_ms = self._t0_wall_ms + mono_ms
        return mono_ms, wall_ms

    def mono_to_wall(self, ts_mono_ms: int) -> int:
        """Translate a stored monotonic ms reading back to wall-clock ms."""
        return self._t0_wall_ms + ts_mono_ms
