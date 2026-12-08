HEARTBEAT_SQL = (
    "INSERT INTO db_failover_heartbeat(id, ts) VALUES (1, now()) "
    "ON CONFLICT (id) DO UPDATE SET ts = now()"
)


def normalize_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (tuple, list)):
        value = value[0] if value else False
    if isinstance(value, str):
        return value.strip().lower() in ("t", "true", "1", "yes")
    return bool(value)


class PGProbe:
    def __init__(self, config=None, sql_executor=None, executor_factory=None):
        self.config = config
        self.sql = sql_executor
        self.factory = executor_factory

    def _executor(self, pod_ip):
        return self.factory(pod_ip) if self.factory else self.sql

    def is_primary(self, pod_ip: str) -> bool:
        return normalize_bool(self._executor(pod_ip).execute("SELECT pg_is_in_recovery()")) is False

    def is_standby(self, pod_ip: str) -> bool:
        return normalize_bool(self._executor(pod_ip).execute("SELECT pg_is_in_recovery()")) is True

    def is_alive(self, pod_ip: str) -> bool:
        try:
            self._executor(pod_ip).execute(HEARTBEAT_SQL)
            return True
        except Exception:
            return False


class RedisProbe:
    def __init__(self, config=None, executor=None, executor_factory=None):
        self.config = config
        self.client = executor
        self.factory = executor_factory

    def _executor(self, pod_ip):
        return self.factory(pod_ip) if self.factory else self.client

    def is_master(self, pod_ip: str) -> bool:
        return self._executor(pod_ip).info().get("role") == "master"

    def is_slave(self, pod_ip: str) -> bool:
        return self._executor(pod_ip).info().get("role") == "slave"

    def is_alive(self, pod_ip: str) -> bool:
        try:
            client = self._executor(pod_ip)
            if not client.ping():
                return False
            client.set("db-failover:heartbeat", "1", ex=30)
            return True
        except Exception:
            return False
