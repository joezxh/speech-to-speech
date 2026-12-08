from controller.executors import build_pg_executor, build_redis_executor


def test_build_pg_executor_uses_config():
    ex = build_pg_executor(
        host="10.233.84.18", user="postgres", password="pw", port=5432, timeout=30,
    )
    assert ex.host == "10.233.84.18"
    assert ex.user == "postgres"
    assert ex.timeout == 30


def test_build_redis_executor_uses_config():
    ex = build_redis_executor(host="10.233.84.12", password="pw", port=6379)
    assert ex.host == "10.233.84.12"
    assert ex.port == 6379
