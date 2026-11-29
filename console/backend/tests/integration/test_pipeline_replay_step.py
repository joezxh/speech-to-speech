"""M6 Task B: POST /pipeline/events/replay-step — single-step playback."""

from __future__ import annotations

import datetime as _dt

import pytest

from app.models import PipelineTurnEvent


def _seed_turn(session, instance_id="inst-1", turn_id="t1", seqs=(1, 2, 3)):
    base = _dt.datetime(2026, 1, 1, 12, 0, 0)
    for i, seq in enumerate(seqs):
        e = PipelineTurnEvent(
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
            kind=["speech_started", "stt_final", "speech_stopped"][i % 3],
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


def test_replay_step_requires_auth(client):
    assert client.post("/api/v1/pipeline/events/replay-step", json={}).status_code == 401


def test_replay_step_requires_instance_id_and_turn_id(client):
    auth = _auth(client)
    r = client.post("/api/v1/pipeline/events/replay-step", json={}, headers=auth)
    assert r.status_code == 400
    r2 = client.post(
        "/api/v1/pipeline/events/replay-step",
        json={"instance_id": "x"},
        headers=auth,
    )
    assert r2.status_code == 400


def test_replay_step_first_frame(client, db_session):
    _seed_turn(db_session, seqs=(10, 20, 30))
    auth = _auth(client)
    r = client.post(
        "/api/v1/pipeline/events/replay-step",
        json={"instance_id": "inst-1", "turn_id": "t1", "last_seq": 0},
        headers=auth,
    )
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["frame"]["seq"] == 10
    assert d["latest_seq"] == 30
    assert d["remaining"] == 2  # 20, 30 left


def test_replay_step_advances(client, db_session):
    _seed_turn(db_session, seqs=(10, 20, 30))
    auth = _auth(client)

    def step(last_seq=0):
        return client.post(
            "/api/v1/pipeline/events/replay-step",
            json={"instance_id": "inst-1", "turn_id": "t1", "last_seq": last_seq},
            headers=auth,
        ).json()["data"]

    d1 = step(0)
    assert d1["frame"]["seq"] == 10
    d2 = step(10)
    assert d2["frame"]["seq"] == 20
    d3 = step(20)
    assert d3["frame"]["seq"] == 30
    d4 = step(30)
    assert d4["frame"] is None  # turn exhausted


def test_replay_step_seq_target_jump(client, db_session):
    _seed_turn(db_session, seqs=(10, 20, 30, 40))
    auth = _auth(client)
    r = client.post(
        "/api/v1/pipeline/events/replay-step",
        json={"instance_id": "inst-1", "turn_id": "t1", "seq_target": 30},
        headers=auth,
    ).json()["data"]
    assert r["frame"]["seq"] == 30


def test_replay_step_seq_target_missing(client, db_session):
    _seed_turn(db_session, seqs=(10, 20))
    auth = _auth(client)
    r = client.post(
        "/api/v1/pipeline/events/replay-step",
        json={"instance_id": "inst-1", "turn_id": "t1", "seq_target": 999},
        headers=auth,
    ).json()["data"]
    assert r["frame"] is None
    assert r["latest_seq"] == 20


def test_replay_step_unknown_turn(client, db_session):
    _seed_turn(db_session, turn_id="t1")
    auth = _auth(client)
    r = client.post(
        "/api/v1/pipeline/events/replay-step",
        json={"instance_id": "inst-1", "turn_id": "unknown", "last_seq": 0},
        headers=auth,
    ).json()["data"]
    assert r["frame"] is None
    assert r["latest_seq"] == 0
