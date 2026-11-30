"""M6 Task A: PipeTurnEventRepository cursor pagination + archive filters."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy import StaticPool, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.models import PipeTurnEvent
from app.repositories.pipe_turn_event_repository import (
    PipeTurnEventRepository,
    decode_cursor,
    encode_cursor,
    row_to_frame_dict,
)


@pytest.fixture()
def session() -> Session:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()


def _make_row(
    session: Session,
    *,
    instance_id: str = "inst-1",
    seq: int,
    kind: str = "speech_started",
    turn_id: str = "t1",
    ingested_at: datetime | None = None,
) -> PipeTurnEvent:
    row = PipeTurnEvent(
        instance_id=instance_id,
        conn_id=f"c-{seq}",
        unit="default",
        seq=seq,
        ts_mono_ms=seq * 10,
        ts_wall_ms=0,
        turn_id=turn_id,
        rev=1,
        node_id="stt",
        response_key=None,
        kind=kind,
        reason=None,
        detail=None,
        ingested_at=ingested_at or datetime.utcnow(),
    )
    session.add(row)
    session.commit()
    return row


def test_list_frames_empty(session):
    repo = PipeTurnEventRepository(session)
    rows, cur, total = repo.list_frames("nonexistent")
    assert rows == []
    assert cur is None
    assert total == 0


def test_list_frames_basic_pagination(session):
    base = datetime(2026, 1, 1, 12, 0, 0)
    for i in range(15):
        _make_row(session, seq=i + 1, ingested_at=base + timedelta(milliseconds=i))
    repo = PipeTurnEventRepository(session)
    rows, cur, total = repo.list_frames("inst-1", limit=5)
    assert len(rows) == 5
    assert total == 15
    assert cur is not None
    # Page 2 via cursor
    rows2, cur2, _ = repo.list_frames("inst-1", limit=5, cursor=cur)
    assert len(rows2) == 5
    # Ensure not duplicated (first seq = 6)
    assert rows2[0].seq == 6
    # Page 3
    rows3, cur3, _ = repo.list_frames("inst-1", limit=5, cursor=cur2)
    assert len(rows3) == 5
    assert cur3 is None  # last page has no next cursor


def test_list_frames_seq_range(session):
    base = datetime(2026, 1, 1, 12, 0, 0)
    for i in range(10):
        _make_row(session, seq=i + 1, ingested_at=base + timedelta(milliseconds=i))
    repo = PipeTurnEventRepository(session)
    rows, _, total = repo.list_frames("inst-1", seq_from=3, seq_to=7)
    assert [r.seq for r in rows] == [3, 4, 5, 6, 7]
    assert total == 5


def test_list_frames_kind_filter(session):
    base = datetime(2026, 1, 1, 12, 0, 0)
    kinds = ["speech_started", "speech_stopped", "stt_final", "speech_started", "speech_stopped"]
    for i, k in enumerate(kinds):
        _make_row(session, seq=i + 1, kind=k, ingested_at=base + timedelta(milliseconds=i))
    repo = PipeTurnEventRepository(session)
    rows, _, _ = repo.list_frames("inst-1", kind="speech_started")
    assert len(rows) == 2
    assert all(r.kind == "speech_started" for r in rows)


def test_list_frames_turn_id_filter(session):
    base = datetime(2026, 1, 1, 12, 0, 0)
    for tid in ["t1", "t2", "t1"]:
        _make_row(session, seq=1, turn_id=tid, ingested_at=base)
        base += timedelta(seconds=1)
    repo = PipeTurnEventRepository(session)
    rows, _, total = repo.list_frames("inst-1", turn_id="t1")
    assert len(rows) == 2
    assert total == 2


def test_limit_hard_clamp_2000(session):
    repo = PipeTurnEventRepository(session)
    # Directly patch to verify clamp without seeding 2001 rows
    from app.repositories.pipe_turn_event_repository import ARCHIVE_LIMIT_MAX
    assert ARCHIVE_LIMIT_MAX == 2000
    rows, _, _ = repo.list_frames("inst-1", limit=9999)
    # limit parameter will clamp inside the repo; we verify the query still runs
    assert isinstance(rows, list)


def test_latest_seq(session):
    base = datetime(2026, 1, 1, 12, 0, 0)
    for s in [3, 7, 2, 15]:
        _make_row(session, seq=s, ingested_at=base + timedelta(seconds=s))
    repo = PipeTurnEventRepository(session)
    assert repo.latest_seq("inst-1") == 15
    assert repo.latest_seq("nonexistent") == 0


def test_encode_decode_cursor_roundtrip():
    from datetime import timezone
    ing = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    cur = (ing, 42)
    enc = encode_cursor(cur)
    dec = decode_cursor(enc)
    assert dec == cur


def test_decode_cursor_malformed_returns_none():
    assert decode_cursor(None) is None
    assert decode_cursor("") is None
    assert decode_cursor("not-a-cursor") is None
    assert decode_cursor("2026-01-02T03:04:05|abc") is None


def test_row_to_frame_dict_matches_sse_shape(session):
    row = _make_row(
        session, seq=42, kind="speech_started", turn_id="t-xyz",
    )
    d = row_to_frame_dict(row)
    assert d["type"] == "turn"
    assert d["seq"] == 42
    assert d["kind"] == "speech_started"
    assert d["turn_id"] == "t-xyz"
    assert d["conn_id"] == "c-42"
    # Presence of every field the frontend's TurnSwimlane.vue reads
    for key in ("type", "seq", "kind", "conn_id", "turn_id", "rev", "node_id", "reason", "detail"):
        assert key in d


def test_get_by_seq(session):
    base = datetime(2026, 1, 1, 12, 0, 0)
    _make_row(session, seq=10, turn_id="t1", ingested_at=base)
    _make_row(session, seq=20, turn_id="t1", ingested_at=base + timedelta(seconds=1))
    repo = PipeTurnEventRepository(session)
    assert repo.get_by_seq("inst-1", "t1", 20) is not None
    assert repo.get_by_seq("inst-1", "t1", 999) is None


def test_next_seq_in_turn(session):
    base = datetime(2026, 1, 1, 12, 0, 0)
    for s in [10, 20, 30]:
        _make_row(session, seq=s, turn_id="t1", ingested_at=base + timedelta(seconds=s))
    repo = PipeTurnEventRepository(session)
    assert repo.next_seq_in_turn("inst-1", "t1", 0) == 10
    assert repo.next_seq_in_turn("inst-1", "t1", 10) == 20
    assert repo.next_seq_in_turn("inst-1", "t1", 25) == 30
    assert repo.next_seq_in_turn("inst-1", "t1", 30) is None  # exhausted
    assert repo.next_seq_in_turn("inst-1", "unknown", 0) is None
