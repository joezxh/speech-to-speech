"""机器关联状态推导纯函数：四态判定、参数三态、徽标集合（TDD RED → GREEN）。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.services.machine_relation_status import (
    BADGE_CONFIG_DRIFT,
    BADGE_CONFIG_PENDING,
    BADGE_PIPELINE_DRIFT,
    BADGE_SNAPSHOT_OFFLINE,
    BADGE_SNAPSHOT_STALE,
    BADGE_SNAPSHOT_UNKNOWN,
    BADGE_UNREGISTERED,
    config_state,
    pipeline_compare,
    relation_badges,
    snapshot_state,
)


class _Snap:
    def __init__(self, reported_at):
        self.reported_at = reported_at


def test_snapshot_state_four_states():
    now = datetime.now(timezone.utc)
    assert snapshot_state(None, now) == "offline"
    assert snapshot_state(_Snap(None), now) == "unknown"
    assert snapshot_state(_Snap(now - timedelta(seconds=10)), now) == "online"
    assert snapshot_state(_Snap(now - timedelta(seconds=200)), now) == "stale"
    # naive datetime 按 UTC 处理，不能因为时区缺失判成未知
    assert snapshot_state(_Snap((now - timedelta(seconds=5)).replace(tzinfo=None)), now) == "online"


def test_pipeline_compare_uses_ack_time_and_spec_hash_presence():
    now = datetime.now(timezone.utc)
    earlier = now - timedelta(minutes=10)
    assert pipeline_compare(
        snap_state="offline", spec_hash="s", deployed_at=earlier, reported_at=now
    ) == "offline"
    assert pipeline_compare(
        snap_state="unknown", spec_hash="s", deployed_at=earlier, reported_at=now
    ) == "unknown"
    assert pipeline_compare(
        snap_state="online", spec_hash="", deployed_at=earlier, reported_at=now
    ) == "unknown"
    assert pipeline_compare(
        snap_state="online", spec_hash="s", deployed_at=None, reported_at=now
    ) == "unknown"
    assert pipeline_compare(
        snap_state="online", spec_hash="s", deployed_at=earlier, reported_at=now
    ) == "match"
    assert pipeline_compare(
        snap_state="online", spec_hash="s", deployed_at=now, reported_at=earlier
    ) == "drift"


def test_config_state_pending_overrides_drift():
    assert config_state("1", "1", None) == "clean"
    assert config_state("1", "2", None) == "drift"
    assert config_state("1", None, None) == "unknown"
    assert config_state("1", "2", "3") == "pending"
    assert config_state("1", "2", "1") == "drift"


def test_relation_badges_include_only_real_conditions():
    badges = relation_badges(
        machine_state="pending_register",
        snap_state="stale",
        compare="drift",
        drift_count=2,
        pending_count=1,
        unverified_services=0,
        unlinked_models=0,
    )
    keys = {item["key"] for item in badges}
    assert keys == {
        BADGE_UNREGISTERED,
        BADGE_SNAPSHOT_STALE,
        BADGE_PIPELINE_DRIFT,
        BADGE_CONFIG_DRIFT,
        BADGE_CONFIG_PENDING,
    }
    assert all(item["reason"] for item in badges)
    assert relation_badges(
        machine_state="ok", snap_state="offline", compare="offline"
    ) == [{"key": BADGE_SNAPSHOT_OFFLINE, "reason": "没有引擎快照上报记录"}]
    assert {item["key"] for item in relation_badges(
        machine_state="ok", snap_state="unknown", compare="unknown"
    )} == {BADGE_SNAPSHOT_UNKNOWN}
