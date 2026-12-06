"""机器关联视图的状态推导（纯函数，全站唯一口径来源）。

后端 relation 端点与前端徽标映射都以此为准；缺数据一律显式
``offline`` / ``unknown`` / ``stale``，绝不填默认值把"没上报"说成"正常"。

本模块无 IO、无数据库访问，可直接单测。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

SnapshotState = Literal["online", "stale", "offline", "unknown"]
PipelineCompare = Literal["match", "drift", "offline", "unknown"]
ConfigState = Literal["clean", "drift", "pending", "unknown"]

# 快照新鲜度阈值（秒）：对齐 agent 心跳节拍（60s）×3。
SNAPSHOT_STALE_S = 180

# 徽标 key 集合（前端 i18n 与徽标组件按此对齐，不要随意改名）。
BADGE_UNREGISTERED = "unregistered"
BADGE_SNAPSHOT_OFFLINE = "snapshot_offline"
BADGE_SNAPSHOT_STALE = "snapshot_stale"
BADGE_SNAPSHOT_UNKNOWN = "snapshot_unknown"
BADGE_PIPELINE_DRIFT = "pipeline_drift"
BADGE_CONFIG_DRIFT = "config_drift"
BADGE_CONFIG_PENDING = "config_pending"
BADGE_SERVICE_UNVERIFIED = "service_unverified"
BADGE_MODEL_UNLINKED = "model_unlinked"

BADGE_KEYS: tuple[str, ...] = (
    BADGE_UNREGISTERED,
    BADGE_SNAPSHOT_OFFLINE,
    BADGE_SNAPSHOT_STALE,
    BADGE_SNAPSHOT_UNKNOWN,
    BADGE_PIPELINE_DRIFT,
    BADGE_CONFIG_DRIFT,
    BADGE_CONFIG_PENDING,
    BADGE_SERVICE_UNVERIFIED,
    BADGE_MODEL_UNLINKED,
)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def snapshot_state(
    snapshot: Any, now: datetime, *, stale_s: int = SNAPSHOT_STALE_S
) -> SnapshotState:
    """快照新鲜度四态。

    - ``offline``：没有快照行（从未上报）
    - ``unknown``：有快照行但没有上报时间（无法判断新鲜度）
    - ``stale``：有上报时间但已超过阈值（机器还在，快照没更新）
    - ``online``：新鲜
    """
    if snapshot is None:
        return "offline"
    reported_at = getattr(snapshot, "reported_at", None)
    if reported_at is None:
        return "unknown"
    age = (now - _aware(reported_at)).total_seconds()
    if age > stale_s:
        return "stale"
    return "online"


def pipeline_compare(
    *,
    snap_state: SnapshotState,
    spec_hash: str | None,
    deployed_at: datetime | None,
    reported_at: datetime | None,
) -> PipelineCompare:
    """console 下发的配置与机器实际运行状态的比对结论。

    口径：快照必须晚于最后一次**被 agent 确认（ack）**的下发，才算生效。

    - ``offline``：没有快照（机器没上报过引擎状态）
    - ``unknown``：快照缺 spec_hash、缺上报时间，或 console 从未拿到 ack
    - ``drift``：快照比最后一次成功下发还早 → 机器跑的不是最新下发配置
    - ``match``：快照晚于最后一次成功下发
    """
    if snap_state == "offline":
        return "offline"
    if snap_state == "unknown":
        return "unknown"
    if not spec_hash:
        return "unknown"
    if deployed_at is None or reported_at is None:
        return "unknown"
    return "match" if _aware(reported_at) >= _aware(deployed_at) else "drift"


def config_state(
    expected: str | None, actual: str | None, draft: str | None
) -> ConfigState:
    """单参数三态。

    - ``pending``：有草稿且草稿与期望值不同（改了还没下发）
    - ``unknown``：期望值或实测值缺失（未上报 ≠ 不漂移）
    - ``drift``：实测值与期望值不一致
    - ``clean``：一致
    """
    if draft is not None and str(draft) != str(expected):
        return "pending"
    if actual is None or expected is None:
        return "unknown"
    return "clean" if str(actual) == str(expected) else "drift"


def relation_badges(
    *,
    machine_state: str,
    snap_state: SnapshotState,
    compare: PipelineCompare,
    drift_count: int = 0,
    pending_count: int = 0,
    unverified_services: int = 0,
    unlinked_models: int = 0,
    stale_s: int = SNAPSHOT_STALE_S,
) -> list[dict[str, str]]:
    """行级徽标集合：每个徽标带判定依据（前端 tooltip 直接用 reason）。"""
    out: list[dict[str, str]] = []
    if machine_state == "pending_register":
        out.append({"key": BADGE_UNREGISTERED, "reason": "机器尚未完成 agent 注册"})
    if snap_state == "offline":
        out.append({"key": BADGE_SNAPSHOT_OFFLINE, "reason": "没有引擎快照上报记录"})
    elif snap_state == "stale":
        out.append(
            {"key": BADGE_SNAPSHOT_STALE, "reason": f"快照超过 {stale_s}s 未更新"}
        )
    elif snap_state == "unknown":
        out.append(
            {"key": BADGE_SNAPSHOT_UNKNOWN, "reason": "快照缺少上报时间，无法判断新鲜度"}
        )
    if compare == "drift":
        out.append(
            {"key": BADGE_PIPELINE_DRIFT, "reason": "管线摘要与引擎快照 digest 不一致"}
        )
    if drift_count > 0:
        out.append({"key": BADGE_CONFIG_DRIFT, "reason": f"{drift_count} 个参数与期望值不一致"})
    if pending_count > 0:
        out.append({"key": BADGE_CONFIG_PENDING, "reason": f"{pending_count} 个参数草稿待下发"})
    if unverified_services > 0:
        out.append(
            {
                "key": BADGE_SERVICE_UNVERIFIED,
                "reason": f"{unverified_services} 个服务未通过 agent 验证",
            }
        )
    if unlinked_models > 0:
        out.append(
            {
                "key": BADGE_MODEL_UNLINKED,
                "reason": f"{unlinked_models} 个模型未关联模型卡片",
            }
        )
    return out
