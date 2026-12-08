from controller.probes import PGProbe, RedisProbe, normalize_bool


def test_normalize_bool_handles_bool_string_tuple():
    assert normalize_bool(True) is True
    assert normalize_bool("t") is True
    assert normalize_bool("f") is False
    assert normalize_bool((False,)) is False
    assert normalize_bool((True,)) is True
    assert normalize_bool("1") is True
    assert normalize_bool("0") is False


def test_redis_alive_does_write_probe():
    class RedisWithSet:
        def __init__(self):
            self.set_calls = []

        def ping(self):
            return True

        def set(self, key, value, ex=None):
            self.set_calls.append((key, value, ex))
            return True

    r = RedisWithSet()
    probe = RedisProbe(executor=r)
    assert probe.is_alive("10.0.0.2") is True
    assert r.set_calls
    key, _, ex = r.set_calls[0]
    assert key == "db-failover:heartbeat"
    assert ex == 30


def test_pg_primary_normalizes_bool_result():
    class Sql:
        def execute(self, sql):
            return False  # psycopg returns bool, not "f"

    # pg_is_in_recovery()=False means the server IS the primary
    assert PGProbe(sql_executor=Sql()).is_primary("10.0.0.1") is True
