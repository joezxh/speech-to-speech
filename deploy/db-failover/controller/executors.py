import os


class PGExecutor:
    """Real PostgreSQL executor using psycopg over TCP with Secret credentials."""

    def __init__(self, host, user, password, port=5432, timeout=30, dbname="postgres"):
        self.host = host
        self.user = user
        self.password = password
        self.port = port
        self.timeout = timeout
        self.dbname = dbname

    def execute(self, sql):
        import psycopg

        with psycopg.connect(
            host=self.host, port=self.port, user=self.user,
            password=self.password, dbname=self.dbname,
            connect_timeout=self.timeout,
        ) as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                if cur.description:
                    row = cur.fetchone()
                    return row[0] if row else None
            conn.commit()
        return "1"


class RedisExecutor:
    """Real Redis executor using redis-py over TCP with Secret credentials."""

    def __init__(self, host, password, port=6379):
        self.host = host
        self.password = password
        self.port = port

    def _client(self):
        import redis

        return redis.Redis(
            host=self.host, port=self.port, password=self.password,
            socket_connect_timeout=5,
        )

    def info(self):
        return self._client().info("replication")

    def ping(self):
        return bool(self._client().ping())

    def set(self, key, value, ex=None):
        return bool(self._client().set(key, value, ex=ex))


def build_pg_executor(host, user=None, password=None, port=5432, timeout=30):
    return PGExecutor(
        host=host,
        user=user or os.getenv("PGUSER", "postgres"),
        password=password if password is not None else os.getenv("PGPASSWORD", ""),
        port=port, timeout=timeout,
    )


def build_redis_executor(host, password=None, port=6379):
    return RedisExecutor(
        host=host,
        password=password if password is not None else os.getenv("REDIS_PASSWORD", ""),
        port=port,
    )
