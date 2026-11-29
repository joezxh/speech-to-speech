"""Thread-safe bounded, non-blocking metric mirror + turn-frame replay buffer.

The data path (handler threads, the sampler thread) calls ``bus.emit(...)`` and
must never block: the hot path cannot wait on a slow SSE consumer. Every
subscriber therefore gets its own bounded ``deque``; when full, the oldest
frame is dropped and a per-category counter is incremented (§6.2 backpressure).

A separate bounded replay buffer holds the most recent ``replay_buffer_size``
*turn* frames (seq-ordered) so a reconnecting client's ``Last-Event-ID`` can
be honoured within the same boot (§6.4). Across boots the SSE endpoint emits a
``gap`` frame instead; the bus is boot-local and never mixes boots.

All mutating access is serialized by a single lock. Subscribers consume via
``drain(sid)`` which atomically takes every pending frame, so the async SSE
sender can read without racing the producers.
"""

from __future__ import annotations

import threading
import uuid
from collections import deque
from typing import Any

Frame = dict[str, Any]

# Drop-priority accounting order (spec §6.2): stats are the least valuable to
# retain under backpressure, turn frames the most. The counter is keyed by the
# *frame's own* category so operators can see which signal class is being lost.
TRACKED_CATEGORIES = ("stats", "session", "turn")


class MetricBus:
    """In-process fan-out + bounded replay of metric frames."""

    def __init__(
        self,
        *,
        replay_buffer_size: int = 512,
        per_subscriber_queue: int = 256,
        boot_id: str | None = None,
    ) -> None:
        self._replay_buffer_size = replay_buffer_size
        self._per_subscriber_queue = per_subscriber_queue
        self._boot_id = boot_id or uuid.uuid4().hex
        self._lock = threading.Lock()
        self._seq = 0
        self._next_sid = 0
        self._subscribers: dict[int, deque[Frame]] = {}
        self._turns: deque[Frame] = deque(maxlen=replay_buffer_size)
        self._dropped: dict[str, int] = {c: 0 for c in TRACKED_CATEGORIES}

    # -- identity / counters -------------------------------------------------

    @property
    def boot_id(self) -> str:
        return self._boot_id

    @property
    def seq(self) -> int:
        with self._lock:
            return self._seq

    def allocate_seq(self) -> int:
        """Reserve the next monotonic seq without fanning out a frame.

        Used for frames sent to a single connecting client (``graph``, ``gap``)
        that must still occupy a unique seq so the client's Last-Event-ID cursor
        stays collision-free with concurrently produced ``turn``/``stats``.
        """
        with self._lock:
            self._seq += 1
            return self._seq

    @property
    def dropped(self) -> dict[str, int]:
        with self._lock:
            return dict(self._dropped)

    @property
    def replay_buffer_size(self) -> int:
        return self._replay_buffer_size

    # -- subscription --------------------------------------------------------

    def subscribe(self) -> tuple[int, deque[Frame]]:
        with self._lock:
            sid = self._next_sid
            self._next_sid += 1
            q: deque[Frame] = deque(maxlen=self._per_subscriber_queue)
            self._subscribers[sid] = q
            return sid, q

    def unsubscribe(self, sid: int) -> None:
        with self._lock:
            self._subscribers.pop(sid, None)

    def drain(self, sid: int) -> list[Frame]:
        """Atomically remove and return all frames pending for *sid*."""
        with self._lock:
            q = self._subscribers.get(sid)
            if q is None:
                return []
            frames = list(q)
            q.clear()
            return frames

    # -- production ----------------------------------------------------------

    def emit(self, frame: Frame, category: str = "turn") -> int:
        """Enrich *frame* with ``seq``/``boot_id`` and fan out (non-blocking).

        Returns the assigned sequence number. Frames whose ``category`` is
        ``"turn"`` are also appended to the replay buffer.
        """
        with self._lock:
            self._seq += 1
            seq = self._seq
            enriched = dict(frame)
            enriched["seq"] = seq
            enriched["boot_id"] = self._boot_id
            if category == "turn":
                self._turns.append(enriched)
            for q in self._subscribers.values():
                if q.maxlen is not None and len(q) >= q.maxlen:
                    self._dropped[category] = self._dropped.get(category, 0) + 1
                q.append(enriched)
            return seq

    # -- replay --------------------------------------------------------------

    def replay_since(
        self, last_seq: int
    ) -> tuple[list[Frame], tuple[int, int] | None]:
        """Return turn frames with ``seq > last_seq`` plus any gap range.

        ``last_seq`` is the highest seq the client already holds (0 = nothing).
        If the buffer has advanced past ``last_seq`` (i.e. ``last_seq`` is
        older than the oldest retained turn), a ``(from_seq, to_seq)`` gap is
        reported alongside whatever frames *are* available; the caller turns
        that into a ``gap`` SSE frame.
        """
        with self._lock:
            turns = list(self._turns)
            if not turns:
                return [], None
            oldest = turns[0]["seq"]
            gap: tuple[int, int] | None = None
            if 0 <= last_seq < oldest - 1:
                # Client saw seq `last_seq`; buffer starts at `oldest`, so the
                # range [last_seq+1 .. oldest-1] is gone.
                gap = (last_seq + 1, oldest - 1)
            frames = [t for t in turns if t["seq"] > last_seq]
            return frames, gap
