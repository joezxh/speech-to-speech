"""Replay-read of archived engine turn frames (M6 §6.4).

All reads go through here so the route layer stays thin; the query shape
(cursor pagination on ``(ingested_at, id)``, filter combination on
``(instance_id, seq range, turn_id, kind)``) is frozen once and reused by
Task B's replay-step and Task D's frontend archive client.

The cursor is the pair ``(ingested_at, id)`` both as raw values — callers
(base64 encoded JSON string) carry it back on the next call.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.models import PipelineTurnEvent

ARCHIVE_LIMIT_MAX = 2000


class TurnEventRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_frames(
        self,
        instance_id: str,
        *,
        seq_from: int | None = None,
        seq_to: int | None = None,
        turn_id: str | None = None,
        kind: str | None = None,
        limit: int = 500,
        cursor: tuple[datetime, int] | None = None,
    ) -> tuple[list[PipelineTurnEvent], tuple[datetime, int] | None, int]:
        """Return (rows, next_cursor, total_count).

        ``next_cursor`` is ``None`` when the query returned fewer rows than
        ``limit``. ``total_count`` is the *full* match count regardless of
        pagination (so the frontend knows whether a cursor is worth chasing).

        Hard clamp: ``limit`` ≤ 2000. ``instance_id`` must be non-empty; callers
        are expected to validate. The DB rowset is sorted by ``(ingested_at, id)``
        to match the cursor ordering; ``seq`` filters restrict which frames are
        eligible but don't change the page order.
        """
        hard_limit = max(1, min(int(limit), ARCHIVE_LIMIT_MAX))

        where = [PipelineTurnEvent.instance_id == instance_id]
        if seq_from is not None:
            where.append(PipelineTurnEvent.seq >= seq_from)
        if seq_to is not None:
            where.append(PipelineTurnEvent.seq <= seq_to)
        if turn_id:
            where.append(PipelineTurnEvent.turn_id == turn_id)
        if kind:
            where.append(PipelineTurnEvent.kind == kind)
        if cursor is not None:
            ing, rid = cursor
            where.append(
                and_(
                    PipelineTurnEvent.ingested_at > ing,
                    PipelineTurnEvent.id > rid,
                )
            )

        stmt = (
            select(PipelineTurnEvent)
            .where(*where)
            .order_by(PipelineTurnEvent.ingested_at.asc(), PipelineTurnEvent.id.asc())
            .limit(hard_limit + 1)
        )
        rows = list(self.session.scalars(stmt))

        # Count the full match set (no limit) — cheap when the index on
        # (instance_id, ingested_at) is used; a seq_from/seq_to range narrows it
        # further.
        count_stmt = select(PipelineTurnEvent).where(*where)
        total = int(self.session.query(count_stmt.subquery()).count())

        next_cursor: tuple[datetime, int] | None = None
        if len(rows) > hard_limit:
            rows = rows[:hard_limit]
            last = rows[-1]
            next_cursor = (last.ingested_at, last.id)

        return rows, next_cursor, total

    def list_turn_range(
        self,
        instance_id: str,
        turn_id: str,
        *,
        limit: int = 500,
    ) -> list[PipelineTurnEvent]:
        """All frames belonging to a single turn (for replay-step Task B)."""
        rows = self.session.scalars(
            select(PipelineTurnEvent)
            .where(
                PipelineTurnEvent.instance_id == instance_id,
                PipelineTurnEvent.turn_id == turn_id,
            )
            .order_by(PipelineTurnEvent.seq.asc())
            .limit(max(1, min(int(limit), ARCHIVE_LIMIT_MAX)))
        )
        return list(rows)

    def latest_seq(self, instance_id: str) -> int:
        """Latest known ``seq`` for this instance; 0 if the table is empty."""
        from sqlalchemy import func

        row = self.session.execute(
            select(func.max(PipelineTurnEvent.seq)).where(
                PipelineTurnEvent.instance_id == instance_id
            )
        ).scalar_one()
        return int(row or 0)

    def get_by_seq(
        self,
        instance_id: str,
        turn_id: str,
        seq: int,
    ) -> PipelineTurnEvent | None:
        """Single frame lookup for step playback (M6 §6.4)."""
        return self.session.scalar(
            select(PipelineTurnEvent).where(
                PipelineTurnEvent.instance_id == instance_id,
                PipelineTurnEvent.turn_id == turn_id,
                PipelineTurnEvent.seq == seq,
            )
        )

    def next_seq_in_turn(
        self,
        instance_id: str,
        turn_id: str,
        last_seq: int,
    ) -> int | None:
        """Return the smallest seq in this turn strictly greater than last_seq."""
        stmt = (
            select(PipelineTurnEvent.seq)
            .where(
                PipelineTurnEvent.instance_id == instance_id,
                PipelineTurnEvent.turn_id == turn_id,
                PipelineTurnEvent.seq > last_seq,
            )
            .order_by(PipelineTurnEvent.seq.asc())
            .limit(1)
        )
        return self.session.execute(stmt).scalar_one_or_none()


def encode_cursor(cursor: tuple[datetime, int] | None) -> str | None:
    """Encode a (ingested_at, id) cursor pair as a string."""
    if cursor is None:
        return None
    ing, rid = cursor
    return f"{ing.isoformat()}|{rid}"


def decode_cursor(raw: str | None) -> tuple[datetime, int] | None:
    """Inverse of :func:`encode_cursor`. Never raises on malformed input."""
    if not raw:
        return None
    try:
        ing_str, rid_str = raw.split("|", 1)
        return (datetime.fromisoformat(ing_str), int(rid_str))
    except (ValueError, AttributeError):
        return None


def row_to_frame_dict(row: PipelineTurnEvent) -> dict[str, Any]:
    """Serialize one archive row into the frame dict the SSE hub emits.

    The SSE hub emits frames with the keys ``{type, seq, kind, conn_id, turn_id,
    rev, node_id, response_key, reason, detail, ts_mono_ms, ts_wall_ms}``. We
    reconstruct that shape here so the frontend's TurnSwimlane.vue renders
    archive frames identically to realtime frames — no dual schema.
    """
    return {
        "type": "turn",
        "seq": int(row.seq),
        "kind": row.kind,
        "conn_id": row.conn_id,
        "unit": row.unit,
        "turn_id": row.turn_id,
        "rev": row.rev,
        "node_id": row.node_id,
        "response_key": row.response_key,
        "reason": row.reason,
        "detail": row.detail or {},
        "ts_mono_ms": row.ts_mono_ms,
        "ts_wall_ms": row.ts_wall_ms,
        "ts_wall_str": row.ingested_at.isoformat() if row.ingested_at else None,
    }
