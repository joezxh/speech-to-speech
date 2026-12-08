import os
from dataclasses import dataclass


@dataclass
class Config:
    probe_interval: int = 3
    failure_threshold: int = 3
    node_not_ready_grace: int = 30
    promote_timeout: int = 30
    switch_cooldown: int = 300
    lease_duration: int = 15
    renew_deadline: int = 10
    retry_period: int = 2
    namespace: str = "db"
    pg_vip: str = "192.168.110.225"
    redis_vip: str = "192.168.110.226"

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            probe_interval=int(os.getenv("FAILOVER_PROBE_INTERVAL", cls.probe_interval)),
            failure_threshold=int(os.getenv("FAILOVER_FAILURE_THRESHOLD", cls.failure_threshold)),
            node_not_ready_grace=int(os.getenv("FAILOVER_NODE_NOT_READY_GRACE", cls.node_not_ready_grace)),
            promote_timeout=int(os.getenv("FAILOVER_PROMOTE_TIMEOUT", cls.promote_timeout)),
            switch_cooldown=int(os.getenv("FAILOVER_SWITCH_COOLDOWN", cls.switch_cooldown)),
            lease_duration=int(os.getenv("FAILOVER_LEASE_DURATION", cls.lease_duration)),
            renew_deadline=int(os.getenv("FAILOVER_RENEW_DEADLINE", cls.renew_deadline)),
            retry_period=int(os.getenv("FAILOVER_RETRY_PERIOD", cls.retry_period)),
            namespace=os.getenv("FAILOVER_NAMESPACE", cls.namespace),
            pg_vip=os.getenv("FAILOVER_PG_VIP", cls.pg_vip),
            redis_vip=os.getenv("FAILOVER_REDIS_VIP", cls.redis_vip),
        )
