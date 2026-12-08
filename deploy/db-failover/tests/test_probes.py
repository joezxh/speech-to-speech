from controller.probes import PGProbe, RedisProbe


class FakeSql:
    def __init__(self, results):
        self.results = results
        self.calls = []

    def execute(self, sql):
        self.calls.append(sql)
        if self.results:
            return self.results.pop(0)
        return "1"


def test_pg_probe_uses_pg_is_in_recovery():
    sql = FakeSql(["f"])
    assert PGProbe(sql_executor=sql).is_primary("10.0.0.1") is True
    assert any("pg_is_in_recovery" in c for c in sql.calls)


def test_pg_write_probe_is_update():
    sql = FakeSql(["1"])
    PGProbe(sql_executor=sql).is_alive("10.0.0.1")
    assert any("ON CONFLICT" in c and "db_failover_heartbeat" in c for c in sql.calls)


def test_pg_probe_not_fooled_by_role_label():
    sql = FakeSql(["f"])
    assert PGProbe(sql_executor=sql).is_primary("10.0.0.1") is True


def test_redis_probe_master_and_slave():
    class FakeRedis:
        def __init__(self, role):
            self.role = role

        def info(self):
            return {"role": self.role}

        def ping(self):
            return True

    assert RedisProbe(executor=FakeRedis("master")).is_master("10.0.0.2") is True
    assert RedisProbe(executor=FakeRedis("slave")).is_slave("10.0.0.2") is True
