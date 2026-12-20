"""Per-session LCP/KV-prefix bookkeeping state machine (W1).

One :class:`LcpSessionState` lives per realtime session inside the KV probe
manager. It is intentionally framework-free: the only tokenizer contract is
``tokenizer.encode(text) -> Sequence[int]`` (the engine chat tokenizer, a
HuggingFace tokenizer, or a test fake all satisfy it).

Thread safety: every mutation and snapshot takes an internal re-entrant lock;
STT callback threads and the event-loop thread may call concurrently.
"""

from __future__ import annotations

import threading
import time
import uuid
from typing import Any, Protocol, Sequence

from speech_to_speech.LLM.lcp_diff import LcpDiff, diff_tokens

__all__ = ["LcpSessionState", "TokenizerLike"]


class TokenizerLike(Protocol):
    """Minimal tokenizer surface required by :meth:`LcpSessionState.apply_hypothesis`."""

    def encode(self, text: str) -> Sequence[int]: ...


def _new_prefix_id() -> str:
    return f"pfx_{uuid.uuid4().hex[:12]}"


class LcpSessionState:
    """Cumulative LCP state for one session's rolling STT hypotheses.

    Attributes:
        session_id: Session key (never empty; callers default to ``"default"``).
        prefix_id: Opaque id for the current reusable prefix generation.
            Regenerated on :meth:`invalidate`.
        version: Monotonic generation counter; incremented on every
            invalidation. Hypothesis applications do not bump it.
        prev_tokens: Token ids of the last applied hypothesis.
        n_reused: Cumulative kept (prefix) tokens across applied hypotheses.
        n_decoded: Cumulative tail/new tokens across applied hypotheses.
        last_diff: Most recent :class:`LcpDiff`, or ``None`` before first apply.
        last_invalidate_reason: Reason string from the latest invalidation.
    """

    def __init__(self, session_id: str = "default", prefix_id: str | None = None) -> None:
        self.session_id: str = session_id or "default"
        self.prefix_id: str = prefix_id or _new_prefix_id()
        self.version: int = 1
        self.prev_tokens: list[int] = []
        self.n_reused: int = 0
        self.n_decoded: int = 0
        self.last_diff: LcpDiff | None = None
        self.last_invalidate_reason: str | None = None
        self.updated_at: float | None = None
        self.invalidated_at: float | None = None
        self._lock = threading.RLock()

    def apply_hypothesis(self, text: str, tokenizer: TokenizerLike | None) -> LcpDiff | None:
        """Tokenize ``text`` and update cumulative LCP stats.

        Returns the computed :class:`LcpDiff`. If tokenization fails for any
        reason (missing tokenizer, ``encode`` raises, non-integer ids), the
        state is left untouched and ``None`` is returned.
        """
        if tokenizer is None:
            return None
        try:
            encoded = tokenizer.encode(text)
            tokens = [int(token) for token in encoded]
        except Exception:
            # Encode failure must never perturb session prefix state.
            return None

        with self._lock:
            diff = diff_tokens(self.prev_tokens, tokens)
            self.last_diff = diff
            self.prev_tokens = tokens
            self.n_reused += diff.kept_tokens
            self.n_decoded += diff.tail_tokens
            self.updated_at = time.time()
            return diff

    def invalidate(self, reason: str = "unspecified") -> None:
        """Drop the reusable prefix and start a new generation.

        Cumulative counters (``n_reused`` / ``n_decoded``) are intentionally
        retained — they are session-lifetime totals, not per-generation.
        """
        with self._lock:
            self.version += 1
            self.prev_tokens = []
            self.last_diff = None
            self.last_invalidate_reason = str(reason) if reason is not None else "unspecified"
            self.invalidated_at = time.time()
            self.prefix_id = _new_prefix_id()

    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-safe point-in-time copy of the state."""
        with self._lock:
            last_diff = self.last_diff.to_dict() if self.last_diff is not None else None
            total = self.n_reused + self.n_decoded
            return {
                "session_id": self.session_id,
                "prefix_id": self.prefix_id,
                "version": self.version,
                "prev_tokens_len": len(self.prev_tokens),
                "n_reused": self.n_reused,
                "n_decoded": self.n_decoded,
                "cumulative_hit_rate": (self.n_reused / total) if total > 0 else None,
                "last_diff": last_diff,
                "last_invalidate_reason": self.last_invalidate_reason,
                "updated_at": self.updated_at,
                "invalidated_at": self.invalidated_at,
            }
