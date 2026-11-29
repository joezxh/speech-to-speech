"""M6 Task A: GET /api/v1/pipeline/events/archive — integration tests."""

from __future__ import annotations

import pytest


def _seed(session, *, instance_id="inst-1", base_seq=1, count=10):
    import datetime as _dt
    from app.models import PipelineTurnEvent

    base = _dt.datetime(2026, 1, 1, 12, 0, 0)
    kinds = ["speech_started", "partial_transcription", "stt_final", "speech_stopped"]
    for i in range(count):
        seq = base_seq + i
        e = PipelineTurnEvent(
            instance_id=instance_id,
            conn_id=f"c-{seq}",
            unit="default",
            seq=seq,
            ts_mono_ms=seq * 10,
            ts_wall_ms=0,
            turn_id=f"t{seq // 3}",
            rev=1,
            node_id="stt",
            response_key=None,
            kind=kinds[i % len(kinds)],
            reason=None,
            detail=None,
            ingested_at=base + _dt.timedelta(milliseconds=seq),
        )
        session.add(e)
    session.commit()


def _auth(client):
    tokens = client.post(
        "/api/v1/auth/login",
        json={"username": "alice", "password": "correct-horse"},
    ).json()["data"]
    return {"Authorization": f"Bearer {tokens['accessToken']}"}


def test_archive_requires_auth(client):
    assert client.get("/api/v1/pipeline/events/archive?instance_id=x").status_code == 401


def test_archive_returns_frames(client, db_session):
    _seed(db_session, count=5)
    auth = _auth(client)
    r = client.get("/api/v1/pipeline/events/archive?instance_id=inst-1", headers=auth)
    assert r.status_code == 200
    data = r.json()["data"]
    assert len(data["frames"]) == 5
    assert data["next_cursor"] is None  # 5 < default limit 500
    assert data["total"] == 5
    # Every frame has the SSE-compatible shape
    for f in data["frames"]:
        assert f["type"] == "turn"
        assert "seq" in f
        assert "kind" in f


def test_archive_pagination_via_cursor(client, db_session):
    _seed(db_session, count=20)
    auth = _auth(client)
    url = "/api/v1/pipeline/events/archive?instance_id=inst-1&limit=7"
    r1 = client.get(url, headers=auth).json()["data"]
    assert len(r1["frames"]) == 7
    assert r1["total"] == 20
    assert r1["next_cursor"] is not None

    r2 = client.get(url + f"&cursor={r1['next_cursor']}", headers=auth).json()["data"]
    assert len(r2["frames"]) == 7
    # Verify no overlap
    r1_seqs = {f["seq"] for f in r1["frames"]}
    r2_seqs = {f["seq"] for f in r2["frames"]}
    assert not (r1_seqs & r2_seqs)

    r3 = client.get(url + f"&cursor={r2['next_cursor']}", headers=auth).json()["data"]
    assert len(r3["frames"]) == 6  # 20 - 14 = 6
    assert r3["next_cursor"] is None


def test_archive_seq_from_to_filter(client, db_session):
    _seed(db_session, count=10)
    auth = _auth(client)
    r = client.get(
        "/api/v1/pipeline/events/archive?instance_id=inst-1&seq_from=4&seq_to=7",
        headers=auth,
    ).json()["data"]
    seqs = [f["seq"] for f in r["frames"]]
    assert seqs == [4, 5, 6, 7]


def test_archive_kind_filter(client, db_session):
    _seed(db_session, count=10)
    auth = _auth(client)
    r = client.get(
        "/api/v1/pipeline/events/archive?instance_id=inst-1&kind=speech_stopped",
        headers=auth,
    ).json()["data"]
    # kinds cycle every 4; speech_stopped appears at seq 4, 8
    assert all(f["kind"] == "speech_stopped" for f in r["frames"])


def test_archive_turn_id_filter(client, db_session):
    _seed(db_session, count=10)
    auth = _auth(client)
    r = client.get(
        "/api/v1/pipeline/events/archive?instance_id=inst-1&turn_id=t1",
        headers=auth,
    ).json()["data"]
    assert all(f["turn_id"] == "t1" for f in r["frames"])


def test_archive_unknown_instance_empty(client, db_session):
    _seed(db_session, count=3)
    auth = _auth(client)
    r = client.get(
        "/api/v1/pipeline/events/archive?instance_id=unknown",
        headers=auth,
    ).json()["data"]
    assert r["frames"] == []
    assert r["total"] == 0


def test_archive_limit_clamped(client, db_session):
    _seed(db_session, count=100)
    auth = _auth(client)
    r = client.get(
        "/api/v1/pipeline/events/archive?instance_id=inst-1&limit=9999",
        headers=auth,
    ).json()["data"]
    # limit is hard-clamped to 2000; 100 well below, so we get all 100.
    assert len(r["frames"]) == 100
    # Verify route-level behavior: returning "limit" echoed back should be the
    # *requested* limit for debugging, not the clamped one — spec says "limit
    # ≤ 2000 hard clamp" so let's check repo clamp directly (we test clamp 2000
    # in the repo unit test).
