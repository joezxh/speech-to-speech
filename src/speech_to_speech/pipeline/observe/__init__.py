"""Observability primitives for pipeline handlers (design §6.1).

M0 landed the bounded timing buffer (``metrics.TimingRing``). M5 adds the
clock anchor, the non-blocking metric mirror, and the process-level sampler
that feed the SSE stream (see ``spec/introspection`` for the /graph snapshot).
"""
