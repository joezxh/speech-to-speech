from controller.main import should_trigger_failover, run_probe_cycle


def test_trigger_after_three_failures():
    assert should_trigger_failover([False, False, False], threshold=3) is True
    assert should_trigger_failover([False, False, True], threshold=3) is False


def test_no_trigger_within_cooldown():
    assert should_trigger_failover(
        [False] * 3, threshold=3, last_switch_seconds_ago=60, cooldown=300
    ) is False


def test_non_leader_never_runs_failover(fake_engine):
    run_probe_cycle(fake_engine, is_leader=False, history=[False] * 3, threshold=3)
    assert fake_engine.run_calls == []
