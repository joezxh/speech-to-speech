from __future__ import annotations

import gzip

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services import ops_allocator, audio_proxy_service, ops_instance_monitor, upstream_resolver
from app.services.bas_instance_registry import BasRuntimeState
from app.services.pool import PoolState

# 启动能力轮要把fake报告替换成当前用例声明的能力，否则"缺能力不该被选中"的
# 用例会被 mock 的全能力报告破坏。
_FAKE_CAPABILITIES: set[str] = set()


@pytest.fixture
def dist(tmp_path, monkeypatch):
    root = tmp_path / "dist"
    root.mkdir()
    (root / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(root))
    return root


@pytest.fixture
def lb_proxy(monkeypatch):
    from sqlalchemy import delete

    from app.db.database import SessionLocal
    from app.models.bas_instance import BasInstance
    from app.repositories.bas_instance_repository import BasInstanceRepository
    from app.services import capability_probe, ops_instance_probe
    from app.services.capability_probe import CapabilityReport
    from app.services.pool import PoolState

    monkeypatch.setattr("app.main.console_settings.lb_mode", "proxy")
    # 启动 probe_all / probe_capabilities_round 会真去探测 http://pipe:8765
    # （并不存在）；伪造健康结果与全能力，注册表才能保留声明的实例。
    monkeypatch.setattr(
        ops_instance_probe,
        "probe_pool",
        lambda base_url, timeout=2.0: ops_instance_probe.PoolProbe(
            ok=True,
            state=PoolState(reachable=True, size=4, in_use=0, units=()),
            probe_ms=1,
        ),
    )

    async def _fake_capabilities(base_urls, timeout=1.0):
        return {
            instance_id: CapabilityReport(available=frozenset(_FAKE_CAPABILITIES))
            for instance_id, _base_url in base_urls
        }

    monkeypatch.setattr(capability_probe, "probe_all_capabilities", _fake_capabilities)
    ops_instance_monitor.reset_for_tests()
    ops_allocator.store._pending.clear()
    ops_allocator.store._held.clear()
    upstream_resolver.reset_inflight()

    yield
    with SessionLocal() as session:
        session.execute(delete(BasInstance).where(BasInstance.instance_id == "pipe"))
        session.commit()


def _register(capabilities, base_url="http://pipe:8765"):
    from app.db.database import SessionLocal
    from app.repositories.bas_instance_repository import BasInstanceRepository

    _FAKE_CAPABILITIES.clear()
    _FAKE_CAPABILITIES.update(capabilities)

    # proxy 模式启动时 probe_all → registry.sync() 会按 DB 清单对齐注册表：只把
    # instance 塞进内存会被 sync 删掉（选台变 503 no_available_instance）。
    # 这里同步把声明行写进 DB，并在 fixture 结束后清掉，避免污染其它测试。
    with SessionLocal() as session:
        BasInstanceRepository(session).upsert_seed(
            instance_id="pipe",
            base_url=base_url,
            weight=1,
            max_sessions_hint=None,
            labels={},
        )
    ops_instance_monitor.registry._states["pipe"] = BasRuntimeState(
        instance_id="pipe",
        base_url=base_url,
        capabilities=frozenset(capabilities),
    )
    ops_instance_monitor.registry.observe_success(
        "pipe", PoolState(reachable=True, size=4, in_use=0, units=()), 5
    )


def _fake_upstream(monkeypatch, handler):
    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        audio_proxy_service,
        "_client",
        lambda *a, **k: httpx.AsyncClient(transport=transport),
    )


def test_the_multipart_boundary_reaches_the_upstream_unchanged(dist, lb_proxy, monkeypatch):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"text": "ok"})

    _register({"asr"})
    _fake_upstream(monkeypatch, handler)
    boundary = "----X9Y"
    body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="a.wav"\r\n\r\n'
        "RIFFDATA\r\n"
        f"--{boundary}--\r\n"
    ).encode()
    with TestClient(create_app()) as client:
        response = client.post(
            "/v1/audio/transcriptions",
            content=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
    assert response.status_code == 200
    # boundary 与 body 都必须逐字到达：重新拼 multipart 是这类代理最常见的 bug 源。
    assert seen[0].headers["content-type"] == f"multipart/form-data; boundary={boundary}"
    assert seen[0].content == body


def test_the_wav_response_has_no_stale_encoding_headers(dist, lb_proxy, monkeypatch):
    # httpx 会解压响应体，但 headers 里仍留着 content-encoding 与压缩前的
    # content-length；照抄就会把 wav 弄坏。上游发真 gzip 字节来复现这个组合。
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=gzip.compress(b"RIFFWAVE"),
            headers={"content-type": "audio/wav", "content-encoding": "gzip"},
        )

    _register({"tts"})
    _fake_upstream(monkeypatch, handler)
    with TestClient(create_app()) as client:
        response = client.post("/v1/audio/speech", content=b"hello")
    assert response.status_code == 200
    assert response.content == b"RIFFWAVE"
    assert response.headers["content-type"] == "audio/wav"
    assert "content-encoding" not in response.headers
    assert int(response.headers["content-length"]) == len(b"RIFFWAVE")


def test_the_bearer_token_is_forwarded_verbatim(dist, lb_proxy, monkeypatch):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"ok": True})

    _register({"voiceprint"})
    _fake_upstream(monkeypatch, handler)
    with TestClient(create_app()) as client:
        client.post(
            "/v1/audio/embeddings", content=b"x", headers={"Authorization": "Bearer vp_key"}
        )
    assert seen[0].headers["authorization"] == "Bearer vp_key"


def test_an_upstream_error_is_passed_through(dist, lb_proxy, monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"code": "unauthorized"}})

    _register({"voiceprint"})
    _fake_upstream(monkeypatch, handler)
    with TestClient(create_app()) as client:
        response = client.get("/v1/audio/embeddings/capability")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_an_oversized_body_never_reaches_the_upstream(dist, lb_proxy, monkeypatch):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={})

    _register({"asr"})
    _fake_upstream(monkeypatch, handler)
    monkeypatch.setattr("app.main.console_settings.lb_audio_max_bytes", 64)
    with TestClient(create_app()) as client:
        response = client.post("/v1/audio/transcriptions", content=b"x" * 128)
    assert response.status_code == 413
    # 413 的错误体是 pipeline 风格（不是 console 的 envelope）
    assert response.json()["error"]["code"] == "request_too_large"
    # 关键：超限时上游一个字节都没收到
    assert seen == []


def test_the_disabled_lb_answers_501_json_not_the_spa(dist, monkeypatch):
    monkeypatch.setattr("app.main.console_settings.lb_mode", "off")
    with TestClient(create_app()) as client:
        response = client.get("/v1/audio/embeddings/capability")
    assert response.status_code == 501
    assert response.json()["error"]["code"] == "lb_disabled"


def test_no_available_instance_answers_503(dist, lb_proxy):
    with TestClient(create_app()) as client:
        response = client.post("/v1/audio/speech", content=b"hi")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "no_available_instance"


def test_an_instance_without_the_capability_is_not_picked(dist, lb_proxy, monkeypatch):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={})

    # 这台机器只有 asr，没有声纹：声纹请求不该发给它。
    _register({"asr"})
    _fake_upstream(monkeypatch, handler)
    with TestClient(create_app()) as client:
        response = client.post("/v1/audio/embeddings", content=b"x")
    assert response.status_code == 503
    assert seen == []
