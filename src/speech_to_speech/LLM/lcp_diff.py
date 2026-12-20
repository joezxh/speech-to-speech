"""Longest-common-prefix (LCP) token diff for streaming hypotheses (W1/KV).

Pure functions only: no I/O, no model dependencies, safe on empty sequences.
The DuplexKit KV bridge keeps a prefix KV cache across revised STT hypotheses;
the LCP between the previous token list and the new one estimates how many
tokens can be reused (``kept_tokens``) versus how many are new/changed
(``tail_tokens``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

__all__ = ["compute_lcp", "LcpDiff", "diff_tokens"]


def compute_lcp(prev: Sequence[int], new: Sequence[int]) -> int:
    """Return the length of the common prefix of two integer token sequences.

    Empty inputs yield ``0``. Token equality is exact integer equality.
    """
    if not prev or not new:
        return 0
    limit = min(len(prev), len(new))
    i = 0
    while i < limit and prev[i] == new[i]:
        i += 1
    return i


@dataclass(frozen=True)
class LcpDiff:
    """Result of comparing two successive hypothesis token sequences.

    Attributes:
        lcp: Length of the longest common prefix.
        kept_tokens: Tokens of the new hypothesis covered by the common prefix
            (reusable KV / already decoded). Equal to ``lcp``.
        tail_tokens: New-hypothesis tokens after the prefix
            (``len(new) - lcp``); these must be (re)decoded.
        fully_hit: ``True`` when the whole new hypothesis is the prefix of the
            previous one (the revision only shortened / confirmed it, zero new
            tokens). Empty ``new`` is treated as a full hit only when both
            sequences are empty-ish; see :func:`diff_tokens`.
    """

    lcp: int
    kept_tokens: int
    tail_tokens: int
    fully_hit: bool

    def to_dict(self) -> dict[str, int | bool]:
        return {
            "lcp": self.lcp,
            "kept_tokens": self.kept_tokens,
            "tail_tokens": self.tail_tokens,
            "fully_hit": self.fully_hit,
        }


def diff_tokens(prev: Sequence[int], new: Sequence[int]) -> LcpDiff:
    """Compute the :class:`LcpDiff` between ``prev`` and ``new`` token lists."""
    lcp = compute_lcp(prev, new)
    kept = lcp
    tail = max(0, len(new) - lcp)
    # A non-empty hypothesis fully covered by the prefix means zero fresh
    # tokens. An empty new hypothesis carries no work either.
    fully_hit = tail == 0
    return LcpDiff(lcp=lcp, kept_tokens=kept, tail_tokens=tail, fully_hit=fully_hit)
