"""W6 KV probe 观测面的 payload 形状。

字段名即前后端契约：历史事件用 snake_case（与表列一致，ORM from_attributes
直接序列化）；配置更新保留引擎侧的 snake_case 参数名（与 D6 配置项一一对应）。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from app.schemas.common import iso_utc


class OpsKVProbeEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ts: datetime
    session_id: str
    turn_id: str | None = None
    event_type: str
    source: str = "engine"
    version: int = 1
    lcp_version: int | None = None
    lcp_kept: int | None = None
    lcp_tail: int | None = None
    n_reused: int | None = None
    n_decoded: int | None = None
    probe_ms: float | None = None
    decision: str | None = None
    confidence: float | None = None
    payload: dict[str, Any] | None = None
    created_at: datetime | None = None

    @field_serializer("ts", "created_at")
    def _serialize_datetime(self, value: datetime | None) -> str | None:
        # sqlite 读回的是 naive datetime；统一过 iso_utc 输出带 Z 的 UTC 串。
        return iso_utc(value)


class OpsKVProbeEventPage(BaseModel):
    items: list[OpsKVProbeEventOut] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 50


class OpsKVProbeStats(BaseModel):
    window_s: int
    session_id: str | None = None
    event_count: int = 0
    by_type: dict[str, int] = Field(default_factory=dict)
    probe_samples: int = 0
    probe_avg_ms: float | None = None
    probe_p50_ms: float | None = None
    probe_p95_ms: float | None = None
    latest_event_ts: str | None = None


class KVProbeConfigUpdate(BaseModel):
    """引擎 kv_probe 热更新 patch。

    全部字段可选（PUT/PATCH 都是局部更新）；`extra="allow"` 让引擎后续新增
    的键无需改 console 即可透传——console 只做鉴权代理，不做字段白名单裁决。
    """

    model_config = ConfigDict(extra="allow")

    enable_streaming_kv_probe: bool | None = None
    kv_probe_bridge_url: str | None = None
    kv_probe_bridge_timeout_ms: int | None = None
    kv_probe_throttle_ms: int | None = None
    kv_probe_min_interval_ms: int | None = None
    kv_probe_enable_audio: bool | None = None
    kv_probe_overlap_enabled: bool | None = None
    kv_probe_controls_turn: bool | None = None
    kv_probe_prefetch_hint: bool | None = None
    kv_lcp_enabled: bool | None = None
    kv_lcp_suffix_only: bool | None = None
    kv_lcp_allowed_hosts: str | None = None
    kv_backchannel_threshold: float | None = None
    kv_probe_ring_size: int | None = None


class KVProbeConfigResult(BaseModel):
    """引擎热更新的聚合结果（与 /internal/config/patch 风格一致）。"""

    applied: list[str] = Field(default_factory=list)
    failed: list[dict[str, Any]] = Field(default_factory=list)
    engine_reachable: bool = True
    # 引擎在「回显整份配置」而非聚合 applied/failed 时携带的原始响应。
    config: dict[str, Any] | None = None
