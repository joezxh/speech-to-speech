"""Observability primitives for pipeline handlers (design §6.1).

M0 landed the bounded timing buffer (``metrics.TimingRing``). M5 adds the
clock anchor, the non-blocking metric mirror, the process-level sampler, and
the pure SSE protocol generator that feed ``GET /internal/metrics/stream``
(see ``spec/introspection`` for the /graph snapshot).
"""

from .clock import ClockAnchor
from .metrics import TimingRing
from .mirror import MetricBus
from .sampler import Sampler, collect_pool_stats
from .sse import metrics_event_stream

__all__ = [
    "ClockAnchor",
    "TimingRing",
    "MetricBus",
    "Sampler",
    "collect_pool_stats",
    "metrics_event_stream",
]
