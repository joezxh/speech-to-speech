from controller.config import Config


def test_config_defaults_match_spec():
    c = Config()
    assert c.probe_interval == 3
    assert c.failure_threshold == 3
    assert c.node_not_ready_grace == 30
    assert c.promote_timeout == 30
    assert c.switch_cooldown == 300
    assert c.lease_duration == 15
    assert c.renew_deadline == 10
    assert c.retry_period == 2
    assert c.namespace == "db"
    assert c.pg_vip == "192.168.110.225"
    assert c.redis_vip == "192.168.110.226"


def test_config_from_env_overrides(monkeypatch):
    monkeypatch.setenv("FAILOVER_PROBE_INTERVAL", "5")
    assert Config.from_env().probe_interval == 5
