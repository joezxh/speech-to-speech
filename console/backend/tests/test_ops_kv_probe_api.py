"""W6 KV probe API：鉴权、分页信封、过滤/统计、引擎代理的成功与降级。

client fixture 与 tests/integration/conftest.py 完全同构（临时 dist、临时库、
覆盖 get_db、播种 alice）；本文件位于 tests/ 根，拿不到 integration 子包的
conftest，所以按 test_turn_latency_api.py 的既定做法在本文件内复制一份。
目录播种仍走根 conftest 的会话级完整 catalog，不做最小 reset。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.errors import ApiError
from app.db.database import get_db
from app.main import create_app
from app.repositories import ops_kv_probe_event_repository as repo
from app.repositories.bas_user_repository import BasUserRepository
from app.services import ops_kv_probe_service as svc
from app.services.auth_service import hash_password, throttle

URL = "/api/v1/ops/kv-probe"


@pytest.fixture(autouse=True)
def _fresh_throttle():
    throttle._hits.clear()
    yield
    throttle._hits.clear()


@pytest.fixture
def client(db_session, monkeypatch, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    BasUserRepository(db_session).create("alice", hash_password("correct-horse"), "admin")
    yield TestClient(app)


def _auth(client: TestClient) -> dict[str, str]:
    tokens = client.post(
        "/api/v1/auth/login", json={"username": "alice", "password": "correct-horse"}
    ).json()["data"]
    return {"Authorization": f"Bearer {tokens['accessToken']}"}


def _event(
    session_id: str,
    event_type: str,
    ts: datetime,
    *,
    turn_id: str | None = "t1",
    probe_ms: float | None = None,
    decision: str | None = None,
    confidence: float | None = None,
    lcp_kept: int | None = None,
) -> dict:
    return {
        "ts": ts,
        "session_id": session_id,
        "turn_id": turn_id,
        "event_type": event_type,
        "source": "engine",
        "version": 1,
        "lcp_version": None,
        "lcp_kept": lcp_kept,
        "lcp_tail": None,
        "n_reused": None,
        "n_decoded": None,
        "probe_ms": probe_ms,
        "decision": decision,
        "confidence": confidence,
        "payload": {"session_id": session_id, "event_type": event_type},
    }


# ---------------------------------------------------------------------------
# 鉴权与信封
# ---------------------------------------------------------------------------


def test_events_requires_auth(client):
    assert client.get(f"{URL}/events").status_code == 401


def test_state_requires_auth(client):
    assert client.get(f"{URL}/state").status_code == 401


def test_config_requires_auth(client):
    assert client.get(f"{URL}/config").status_code == 401
    assert client.patch(f"{URL}/config", json={"kv_lcp_enabled": True}).status_code == 401


def test_empty_page_envelope(client):
    response = client.get(f"{URL}/events", headers=_auth(client))
    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 200
    assert body["message"] == "success"
    assert body["data"] == {"items": [], "total": 0, "page": 1, "page_size": 50}


def test_invalid_pagination_is_invalid_parameter(client):
    headers = _auth(client)
    assert client.get(f"{URL}/events?page=0", headers=headers).status_code == 400
    too_big = client.get(f"{URL}/events?page_size=201", headers=headers)
    assert too_big.status_code == 400
    assert too_big.json()["code"] == "invalid_parameter"
    bad_window = client.get(f"{URL}/stats?window_s=0", headers=headers)
    assert bad_window.status_code == 400
    assert bad_window.json()["code"] == "invalid_parameter"


# ---------------------------------------------------------------------------
# 过滤 / 分页 / 排序
# ---------------------------------------------------------------------------


def test_filters_pagination_and_ordering(client, db_session):
    now = datetime.now(UTC).replace(microsecond=0)
    repo.add_many(
        db_session,
        [
            _event("s-a", "probe", now - timedelta(minutes=3)),
            _event("s-a", "hit", now - timedelta(minutes=2)),
            _event("s-b", "probe", now - timedelta(minutes=1)),
        ],
    )
    headers = _auth(client)

    body = client.get(f"{URL}/events", headers=headers).json()["data"]
    assert body["total"] == 3
    assert [item["session_id"] for item in body["items"]] == ["s-b", "s-a", "s-a"]
    # 时间序列输出为带 Z 的 UTC 串，ORM 字段被展开。
    assert body["items"][0]["ts"].endswith("Z")
    assert body["items"][0]["payload"]["session_id"] == "s-b"

    only_a = client.get(f"{URL}/events?session_id=s-a", headers=headers).json()["data"]
    assert only_a["total"] == 2
    assert [item["event_type"] for item in only_a["items"]] == ["hit", "probe"]

    probes = client.get(f"{URL}/events?event_type=probe", headers=headers).json()["data"]
    assert probes["total"] == 2

    one = client.get(
        f"{URL}/events?session_id=s-a&event_type=probe", headers=headers
    ).json()["data"]
    assert one["total"] == 1
    assert one["items"][0]["session_id"] == "s-a"

    page1 = client.get(f"{URL}/events?page=1&page_size=1", headers=headers).json()["data"]
    assert page1["total"] == 3
    assert page1["page_size"] == 1
    assert len(page1["items"]) == 1
    assert page1["items"][0]["session_id"] == "s-b"

    page2 = client.get(f"{URL}/events?page=2&page_size=1", headers=headers).json()["data"]
    assert page2["items"][0]["session_id"] == "s-a"
    assert page2["items"][0]["event_type"] == "hit"

    # since 取中间时刻（-150s），只保留后两行。
    since = (now - timedelta(seconds=150)).isoformat().replace("+00:00", "Z")
    recent = client.get(f"{URL}/events?since={since}", headers=headers).json()["data"]
    assert recent["total"] == 2

    # 越界页不是错误，只是空 items。
    far = client.get(f"{URL}/events?page=99&page_size=1", headers=headers).json()["data"]
    assert far["items"] == []
    assert far["total"] == 3


# ---------------------------------------------------------------------------
# stats 聚合
# ---------------------------------------------------------------------------


def test_stats_aggregation(client, db_session):
    now = datetime.now(UTC)
    repo.add_many(
        db_session,
        [
            _event("s-stats", "probe", now - timedelta(seconds=30), probe_ms=10.0),
            _event("s-stats", "probe", now - timedelta(seconds=20), probe_ms=20.0),
            _event("s-stats", "probe", now - timedelta(seconds=10), probe_ms=30.0),
            _event("s-stats", "hit", now - timedelta(seconds=5), probe_ms=40.0),
            # 另一个会话的离群样本不得混进过滤结果。
            _event("s-other", "probe", now, probe_ms=999.0),
        ],
    )
    headers = _auth(client)

    data = client.get(f"{URL}/stats?session_id=s-stats&window_s=3600", headers=headers).json()[
        "data"
    ]
    assert data["event_count"] == 4
    assert data["by_type"] == {"probe": 3, "hit": 1}
    assert data["probe_samples"] == 4
    assert data["probe_avg_ms"] == 25.0
    # nearest-rank：p50 取第 ceil(0.5*4)-1=1 个下标 → 20；p95 取最大 → 40。
    assert data["probe_p50_ms"] == 20.0
    assert data["probe_p95_ms"] == 40.0
    assert data["latest_event_ts"] is not None
    assert data["window_s"] == 3600
    assert data["session_id"] == "s-stats"

    # 窄窗口（8 秒）只覆盖 -5s 的最近 1 行，排除 -10s 及更早样本。
    narrow = client.get(
        f"{URL}/stats?session_id=s-stats&window_s=8", headers=headers
    ).json()["data"]
    assert narrow["event_count"] == 1
    assert narrow["probe_samples"] == 1


# ---------------------------------------------------------------------------
# 引擎代理：mock service 函数，不发真实网络
# ---------------------------------------------------------------------------


def test_state_proxy_success_passes_query(client, monkeypatch):
    captured: dict = {}

    def fake_state(*, session_id=None, limit=100):
        captured["session_id"] = session_id
        captured["limit"] = limit
        return {
            "enabled": True,
            "engine_reachable": True,
            "events": [{"seq": 1, "event_type": "probe"}],
            "stats": {"n": 1},
        }

    monkeypatch.setattr(svc, "get_engine_state", fake_state)
    response = client.get(f"{URL}/state?session_id=s1&limit=5", headers=_auth(client))
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["engine_reachable"] is True
    assert data["events"] == [{"seq": 1, "event_type": "probe"}]
    assert captured == {"session_id": "s1", "limit": 5}


def test_state_engine_unreachable_is_structured_degradation(client, monkeypatch):
    def degraded(*, session_id=None, limit=100):
        return {
            "enabled": False,
            "engine_reachable": False,
            "events": [],
            "stats": None,
            "reason": "kv_probe_engine_unreachable: connection refused",
        }

    monkeypatch.setattr(svc, "get_engine_state", degraded)
    response = client.get(f"{URL}/state", headers=_auth(client))
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["enabled"] is False
    assert data["engine_reachable"] is False
    assert data["events"] == []
    assert data["stats"] is None
    assert "connection refused" in data["reason"]


def test_config_get_proxy_success(client, monkeypatch):
    monkeypatch.setattr(
        svc,
        "get_engine_config",
        lambda: {"enable_streaming_kv_probe": True, "kv_probe_ring_size": 128},
    )
    response = client.get(f"{URL}/config", headers=_auth(client))
    assert response.status_code == 200
    assert response.json()["data"]["kv_probe_ring_size"] == 128


def test_config_get_unreachable_uses_error_envelope(client, monkeypatch):
    def raise_503():
        raise ApiError("kv_probe_engine_unreachable", "engine down", 503)

    monkeypatch.setattr(svc, "get_engine_config", raise_503)
    response = client.get(f"{URL}/config", headers=_auth(client))
    assert response.status_code == 503
    body = response.json()
    assert body["code"] == "kv_probe_engine_unreachable"
    assert "engine down" in body["message"]


def test_config_put_and_patch_success(client, monkeypatch):
    captured: dict = {}

    def fake_patch(patch):
        captured.update(patch)
        return {
            "applied": sorted(patch.keys()),
            "failed": [],
            "engine_reachable": True,
        }

    monkeypatch.setattr(svc, "patch_engine_config", fake_patch)
    headers = _auth(client)
    payload = {"kv_lcp_enabled": True, "kv_probe_throttle_ms": 300}

    for method in ("put", "patch"):
        response = getattr(client, method)(f"{URL}/config", json=payload, headers=headers)
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["applied"] == ["kv_lcp_enabled", "kv_probe_throttle_ms"]
        assert data["failed"] == []
        assert data["engine_reachable"] is True

    assert captured["kv_lcp_enabled"] is True
    assert captured["kv_probe_throttle_ms"] == 300


def test_config_patch_passes_unknown_keys_through(client, monkeypatch):
    captured: dict = {}

    def fake_patch(patch):
        captured.update(patch)
        return {"applied": sorted(patch), "failed": [], "engine_reachable": True}

    monkeypatch.setattr(svc, "patch_engine_config", fake_patch)
    response = client.patch(
        f"{URL}/config",
        json={"future_engine_key": "on", "kv_lcp_enabled": False},
        headers=_auth(client),
    )
    assert response.status_code == 200
    assert captured["future_engine_key"] == "on"
    assert captured["kv_lcp_enabled"] is False


def test_empty_config_patch_is_invalid_parameter(client):
    response = client.patch(f"{URL}/config", json={}, headers=_auth(client))
    assert response.status_code == 400
    assert response.json()["code"] == "invalid_parameter"


def test_config_patch_engine_unreachable_returns_field_failure(client, monkeypatch):
    def degraded(patch):
        return {
            "applied": [],
            "failed": [
                {
                    "field": "*",
                    "reason": "engine_unreachable: kv_probe_engine_unreachable: refused",
                }
            ],
            "engine_reachable": False,
        }

    monkeypatch.setattr(svc, "patch_engine_config", degraded)
    response = client.put(
        f"{URL}/config", json={"kv_lcp_enabled": True}, headers=_auth(client)
    )
    # 注意：PATCH 失败按契约不是 5xx，而是 200 + 字段级 failed。
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["applied"] == []
    assert data["engine_reachable"] is False
    assert data["failed"][0]["field"] == "*"
    assert data["failed"][0]["reason"].startswith("engine_unreachable:")


# ---------------------------------------------------------------------------
# service 层真实降级逻辑（mock 底层 _engine_request，验证包装本身）
# ---------------------------------------------------------------------------


def test_service_state_degrades_without_raising(monkeypatch):
    def boom(method, path, **kwargs):
        raise ApiError("kv_probe_engine_unreachable", "connection refused", 503)

    monkeypatch.setattr(svc, "_engine_request", boom)
    data = svc.get_engine_state(session_id="s1", limit=10)
    assert data["enabled"] is False
    assert data["engine_reachable"] is False
    assert data["events"] == []
    assert data["stats"] is None
    assert data["reason"].startswith("kv_probe_engine_unreachable")


def test_service_patch_wraps_unreachable_as_field_failure(monkeypatch):
    def boom(method, path, **kwargs):
        raise ApiError("kv_probe_engine_unreachable", "connection refused", 503)

    monkeypatch.setattr(svc, "_engine_request", boom)
    result = svc.patch_engine_config({"kv_lcp_enabled": True})
    assert result["applied"] == []
    assert result["engine_reachable"] is False
    assert result["failed"][0]["field"] == "*"
    assert result["failed"][0]["reason"].startswith("engine_unreachable:")


def test_service_config_get_propagates_api_error(monkeypatch):
    def boom(method, path, **kwargs):
        raise ApiError("kv_probe_endpoint_missing", "no route", 501)

    monkeypatch.setattr(svc, "_engine_request", boom)
    with pytest.raises(ApiError) as exc_info:
        svc.get_engine_config()
    assert exc_info.value.status == 501
    assert exc_info.value.code == "kv_probe_endpoint_missing"
