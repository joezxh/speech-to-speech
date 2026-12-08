from datetime import datetime, timezone

LEASE_NAME = "db-failover-controller"
SPEC_KEYS = ("leaseDurationSeconds", "renewDeadlineSeconds", "retryPeriodSeconds")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class LeaderElector:
    def __init__(self, client, config=None, identity: str = "unknown", namespace: str = "db"):
        self.client = client
        self.config = config
        self.identity = identity
        self.namespace = namespace
        self._leader = False

    def _spec(self) -> dict:
        c = self.config
        return {
            "leaseDurationSeconds": getattr(c, "lease_duration", 15) if c else 15,
            "renewDeadlineSeconds": getattr(c, "renew_deadline", 10) if c else 10,
            "retryPeriodSeconds": getattr(c, "retry_period", 2) if c else 2,
            "holderIdentity": self.identity,
            "leaseTransitions": 0,
            "acquireTime": _now(),
            "renewTime": _now(),
        }

    def acquire(self) -> bool:
        try:
            lease = self.client.read_namespaced_lease(LEASE_NAME, self.namespace)
            holder = getattr(lease.spec, "holderIdentity", None)
            if holder in (None, "", self.identity):
                new_spec = dict(vars(lease.spec))
                new_spec["holderIdentity"] = self.identity
                new_spec["renewTime"] = _now()
                self.client.patch_namespaced_lease(
                    LEASE_NAME, self.namespace, {"spec": new_spec}
                )
                self._leader = True
            else:
                self._leader = False
        except KeyError:
            self.client.create_namespaced_lease(
                self.namespace,
                {"metadata": {"name": LEASE_NAME}, "spec": self._spec()},
            )
            self._leader = True
        return self._leader

    def renew(self) -> bool:
        if not self._leader:
            return False
        try:
            self.client.patch_namespaced_lease(
                LEASE_NAME, self.namespace, {"spec": {"renewTime": _now()}}
            )
            return True
        except Exception:
            self._leader = False
            return False

    def is_leader(self) -> bool:
        return self._leader
