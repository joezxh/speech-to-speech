from controller.failover import FailoverEngine


def test_pg_failover_order(engine_with_fakes):
    result = engine_with_fakes.run("pg", reason="probe_failed")
    assert result.success is True
    assert result.steps == [
        "confirm_standby", "fence", "promote", "write_promoted_marker",
        "mark_primary", "demote_old", "save_state",
    ]


def test_demote_removes_failover_label(engine_with_fakes):
    engine_with_fakes.run("pg", reason="probe_failed")
    old = engine_with_fakes.ops.pods["postgres-standby-0"]["labels"]
    assert "app" not in old
    assert "role" not in old or old["role"] == "standby"


def test_abort_if_standby_unavailable(engine_with_fakes):
    engine_with_fakes.pg_standby_available = False
    result = engine_with_fakes.run("pg", reason="probe_failed")
    assert result.success is False
    assert "confirm_standby" in result.steps and "promote" not in result.steps


def test_redis_failover_uses_replicaof_no_one(engine_with_fakes):
    result = engine_with_fakes.run("redis", reason="probe_failed")
    assert any("REPLICAOF NO ONE" in c for c in engine_with_fakes.redis_commands)
    assert result.success is True
