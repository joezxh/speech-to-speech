from datetime import datetime, timezone, timedelta
from controller.main import collect_probes, should_trigger_failover


def _iso(dt):
    return dt.isoformat().replace("+00:00", "Z")


class MockProbe:
    def __init__(self, alive=True, role_ok=True):
        self.alive = alive
        self.role_ok = role_ok
        self.calls = []

    def is_alive(self, ip):
        self.calls.append(("alive", ip))
        return self.alive

    def is_master(self, ip):
        self.calls.append(("master", ip))
        return self.role_ok

    def is_primary(self, ip):
        self.calls.append(("primary", ip))
        return self.role_ok


def test_collect_probes_uses_real_probe_and_role():
    p = MockProbe(alive=True, role_ok=True)
    healthy = collect_probes("redis", "10.0.0.2", p)
    assert healthy is True
    assert ("alive", "10.0.0.2") in p.calls
    assert ("master", "10.0.0.2") in p.calls


def test_collect_probes_false_on_dead_or_wrong_role():
    p = MockProbe(alive=False, role_ok=True)
    assert collect_probes("redis", "10.0.0.2", p) is False
    p2 = MockProbe(alive=True, role_ok=False)
    assert collect_probes("pg", "10.0.0.1", p2) is False


def test_cooldown_blocks_recent_switch():
    recent = _iso(datetime.now(timezone.utc) - timedelta(seconds=60))
    assert should_trigger_failover(
        [False, False, False], threshold=3,
        last_switch_ts=recent, cooldown=300,
    ) is False


def test_cooldown_allows_after_window():
    old = _iso(datetime.now(timezone.utc) - timedelta(seconds=400))
    assert should_trigger_failover(
        [False, False, False], threshold=3,
        last_switch_ts=old, cooldown=300,
    ) is True
