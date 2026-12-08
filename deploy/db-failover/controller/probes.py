HEARTBEAT_SQL = (
    "INSERT INTO db_failover_heartbeat(id, ts) VALUES (1, now()) "
    "ON CONFLICT (id) DO UPDATE SET ts = now()"
)


class PGProbe:
    def __init__(self, config=None, sql_executor=None):
        self.config = config
        self.sql = sql_executor

    def is_primary(self, pod_ip: str) -> bool:
        # Primary is defined by pg_is_in_recovery() == 'f', never by Pod labels.
        return self.sql.execute("SELECT pg_is_in_recovery()").strip() == "f"

    def is_standby(self, pod_ip: str) -> bool:
        return self.sql.execute("SELECT pg_is_in_recovery()").strip() == "t"

    def is_alive(self, pod_ip: str) -> bool:
        # A real write is the only probe that proves the server is writable.
        try:
            self.sql.execute(HEARTBEAT_SQL)
            return True
        except Exception:
            return False


class RedisProbe:
    def __init__(self, config=None, executor=None):
        self.config = config
        self.client = executor

    def is_master(self, pod_ip: str) -> bool:
        return self.client.info().get("role") == "master"

    def is_slave(self, pod_ip: str) -> bool:
        return self.client.info().get("role") == "slave"

    def is_alive(self, pod_ip: str) -> bool:
        try:
            return bool(self.client.ping())
        except Exception:
            return False
