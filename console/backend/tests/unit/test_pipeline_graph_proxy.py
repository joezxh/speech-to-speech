"""M5 Task F: get_graph_for_instance returns structured offline, never raises."""

from __future__ import annotations

import httpx
import pytest

from app.services import pipeline_validate_service as pvs


class _FakeResp:
    def __init__(self, status_code: int, payload=None) -> None:
        self.status_code = status_code
        self._payload = payload if payload is not None else {}

    def json(self):
        return self._payload


@pytest.fixture(autouse=True)
def _reset_env(monkeypatch):
    monkeypatch.setenv("S2S_INTERNAL_TOKEN", "tok")
    monkeypatch.setattr("app.config.console.pipeline_base_url", "http://engine")
    yield


def test_success_returns_graph(monkeypatch):
    monkeypatch.setattr(
        pvs.httpx, "get", lambda *a, **k: _FakeResp(200, {"nodes": [], "edges": []})
    )
    res = pvs.get_graph_for_instance("inst", session=object())
    assert res["offline"] is False
    assert res["reason"] is None
    assert res["graph"] == {"nodes": [], "edges": []}


def test_connect_error_is_offline_unreachable(monkeypatch):
    def boom(*a, **k):
        raise httpx.ConnectError("nope")

    monkeypatch.setattr(pvs.httpx, "get", boom)
    res = pvs.get_graph_for_instance("inst", session=object())
    assert res["offline"] is True
    assert res["graph"] is None
    assert res["reason"] == "unreachable"


def test_http_503_is_offline(monkeypatch):
    monkeypatch.setattr(pvs.httpx, "get", lambda *a, **k: _FakeResp(503))
    res = pvs.get_graph_for_instance("inst", session=object())
    assert res["offline"] is True
    assert res["reason"] == "http_503"


def test_missing_base_url_is_not_configured(monkeypatch):
    monkeypatch.setattr("app.config.console.pipeline_base_url", "")
    res = pvs.get_graph_for_instance("inst", session=object())
    assert res["offline"] is True
    assert res["reason"] == "not_configured"


def test_missing_token_is_token_missing(monkeypatch):
    monkeypatch.delenv("S2S_INTERNAL_TOKEN", raising=False)
    res = pvs.get_graph_for_instance("inst", session=object())
    assert res["offline"] is True
    assert res["reason"] == "token_missing"


def test_never_raises_on_broken_session(monkeypatch):
    # A session whose instance lookup explodes must fall back, not propagate.
    class BrokenSession:
        def __init__(self):
            raise RuntimeError("boom")  # not raised until query path, but guard anyway

    monkeypatch.setattr(pvs.httpx, "get", lambda *a, **k: _FakeResp(200, {"ok": True}))
    # object() session: InstanceRepository(session).get_by_instance_id will fail
    # inside the try/except and fall back to console.pipeline_base_url.
    res = pvs.get_graph_for_instance("inst", session=object())
    assert res["offline"] is False
    assert res["graph"] == {"ok": True}
