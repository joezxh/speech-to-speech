"""agent → 本机 pipeline 的回环客户端（内部端点统一 Bearer 鉴权）。

console 不直连引擎；agent 在本机通过 127.0.0.1 + ``S2S_INTERNAL_TOKEN``
访问内部端点。令牌缺失一律失败，绝不伪造空数据。
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

import httpx

from speech_to_speech.agent.collectors import pipeline_port
from speech_to_speech.unified_settings import get_settings


class EngineClient:
    def __init__(self, port: int = 8765, *, host: str = "127.0.0.1", timeout: float = 10.0) -> None:
        self.base_url = f"http://{host}:{int(port)}"
        self.timeout = timeout

    @classmethod
    def from_settings(cls, settings: Any, *, timeout: float = 10.0) -> "EngineClient":
        """端口取 agent 声明（env 可覆盖），与 workload 采集共用同一真源。"""
        host = get_settings().get_str("runtime.agent.pipeline_host", "127.0.0.1").strip() or "127.0.0.1"
        declared_port = int(get_settings().get_str("runtime.agent.pipeline_port", "0").strip() or 0)
        return cls(port=declared_port or pipeline_port(settings), host=host, timeout=timeout)

    def _headers(self) -> dict[str, str]:
        token = get_settings().get_str("integrations.internal.token", "").strip()
        if not token:
            raise RuntimeError("S2S_INTERNAL_TOKEN is not configured")
        return {"Authorization": f"Bearer {token}"}

    def _get_json(self, path: str) -> dict[str, Any]:
        response = httpx.get(
            f"{self.base_url}{path}", headers=self._headers(), timeout=self.timeout
        )
        response.raise_for_status()
        return response.json()

    def _post_json(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        response = httpx.post(
            f"{self.base_url}{path}", json=body, headers=self._headers(), timeout=self.timeout
        )
        response.raise_for_status()
        return response.json()

    def get_catalog(self) -> dict[str, Any]:
        return self._get_json("/internal/catalog")

    def get_graph(self) -> dict[str, Any]:
        return self._get_json("/internal/graph")

    def get_model_cards(self) -> dict[str, Any]:
        return self._get_json("/internal/model-cards")

    def get_engine_info(self) -> dict[str, Any]:
        """运行态信息：能力矩阵 + 实例池；只读，不修改引擎状态。"""
        return {
            "capabilities": self._get_json("/v1/realtime/capabilities"),
            "pool": self._get_json("/v1/pool"),
        }

    def validate(self, yaml_text: str, environ: dict[str, str] | None = None) -> dict[str, Any]:
        return self._post_json(
            "/internal/validate", {"yaml_text": yaml_text, "environ": environ or {}}
        )

    def metrics_stream(self, last_event_id: str | None = None) -> Iterator[str]:
        """SSE 原始行流；调用方负责攒批、重连与 gap 标记（Task 0.4）。"""
        headers = self._headers()
        if last_event_id:
            headers["Last-Event-ID"] = last_event_id
        with httpx.stream(
            "GET", f"{self.base_url}/internal/metrics/stream", headers=headers, timeout=None
        ) as response:
            response.raise_for_status()
            yield from response.iter_lines()
