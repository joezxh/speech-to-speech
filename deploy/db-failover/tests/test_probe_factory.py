from controller.probes import PGProbe, RedisProbe


class Sql:
    def __init__(self):
        self.executed = []

    def execute(self, sql):
        self.executed.append(sql)
        return "f"


def test_pg_probe_uses_executor_factory_by_ip():
    created = []

    def factory(ip):
        s = Sql()
        created.append((ip, s))
        return s

    probe = PGProbe(executor_factory=factory)
    probe.is_primary("10.0.0.1")
    assert created and created[0][0] == "10.0.0.1"
    assert created[0][1].executed


def test_redis_probe_uses_executor_factory_by_ip():
    class R:
        def info(self): return {"role": "master"}
        def ping(self): return True
        def set(self, k, v, ex=None): return True

    created = []
    probe = RedisProbe(executor_factory=lambda ip: created.append(ip) or R())
    assert probe.is_master("10.0.0.2") is True
    assert created == ["10.0.0.2"]
