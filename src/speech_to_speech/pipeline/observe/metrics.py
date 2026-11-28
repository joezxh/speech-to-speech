"""Bounded per-handler timing ring buffer.

Replaces the unbounded ``_times`` list on BaseHandler: memory stays flat no
matter how long a session runs. Single-writer (the handler thread), readers
only sample — plain deque operations are safe under the GIL.
"""

from __future__ import annotations

import math
from collections import deque


class TimingRing:
    """Fixed-capacity ring of ``(duration_s, ts_mono_s)`` samples, old -> new."""

    def __init__(self, capacity: int = 256) -> None:
        self._samples: deque[tuple[float, float]] = deque(maxlen=capacity)

    def record(self, duration_s: float, ts_mono_s: float) -> None:
        self._samples.append((duration_s, ts_mono_s))

    def snapshot(self) -> list[tuple[float, float]]:
        return list(self._samples)

    def last(self) -> float | None:
        return self._samples[-1][0] if self._samples else None

    def p50(self) -> float | None:
        return self._percentile(0.50)

    def p95(self) -> float | None:
        return self._percentile(0.95)

    def _percentile(self, q: float) -> float | None:
        if not self._samples:
            return None
        # Nearest-rank: no interpolation, no dependency.
        values = sorted(duration for duration, _ in self._samples)
        rank = int(math.ceil(q * len(values)))
        return values[min(len(values) - 1, rank - 1)]
