from datetime import datetime, timezone

LEASE_NAME = "db-failover-controller"


def _now_dt():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.isoformat().replace("+00:00", "Z")


def _parse(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def _api_status(exc):
    return getattr(exc, "status", None)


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
            "acquireTime": _iso(_now_dt()),
            "renewTime": _iso(_now_dt()),
        }

    def _spec_dict(self, lease) -> dict:
        raw = getattr(lease, "spec", lease)
        if isinstance(raw, dict):
            return dict(raw)
        # kubernetes client objects store camelCase attrs; prefer those,
        # fall back to snake_case for fake objects.
        out = {}
        for camel, snake in [
            ("holderIdentity", "holder_identity"),
            ("renewTime", "renew_time"),
            ("acquireTime", "acquire_time"),
            ("leaseDurationSeconds", "lease_duration_seconds"),
            ("renewDeadlineSeconds", "renew_deadline_seconds"),
            ("retryPeriodSeconds", "retry_period_seconds"),
            ("leaseTransitions", "lease_transitions"),
        ]:
            val = getattr(raw, camel, None)
            if val is None:
                val = getattr(raw, snake, None)
            if val is not None:
                out[camel] = val
        return out

    def _is_expired(self, spec: dict) -> bool:
        renew = _parse(spec.get("renewTime"))
        if renew is None:
            return True
        duration = spec.get("leaseDurationSeconds", 15) or 15
        deadline = spec.get("renewDeadlineSeconds", 10) or 10
        return _now_dt() > timedelta_from(renew, duration + deadline)

    def acquire(self) -> bool:
        try:
            lease = self.client.read_namespaced_lease(LEASE_NAME, self.namespace)
        except Exception as exc:
            if _api_status(exc) == 404 or isinstance(exc, KeyError):
                try:
                    self.client.create_namespaced_lease(
                        self.namespace,
                        {"metadata": {"name": LEASE_NAME}, "spec": self._spec()},
                    )
                    self._leader = True
                except Exception as create_exc:
                    # 409 = another replica won the create race
                    self._leader = False
            else:
                self._leader = False
            return self._leader

        spec = self._spec_dict(lease)
        holder = spec.get("holderIdentity")
        if holder in (None, "", self.identity) or self._is_expired(spec):
            spec["holderIdentity"] = self.identity
            spec["renewTime"] = _iso(_now_dt())
            spec["leaseTransitions"] = (spec.get("leaseTransitions") or 0) + 1
            try:
                self.client.patch_namespaced_lease(
                    LEASE_NAME, self.namespace, {"spec": spec}
                )
            except Exception:
                self._leader = False
            else:
                self._leader = True
        else:
            self._leader = False
        return self._leader

    def renew(self) -> bool:
        if not self._leader:
            return False
        try:
            self.client.patch_namespaced_lease(
                LEASE_NAME, self.namespace, {"spec": {"renewTime": _iso(_now_dt())}}
            )
            return True
        except Exception:
            self._leader = False
            return False

    def is_leader(self) -> bool:
        return self._leader


def timedelta_from(dt, seconds):
    from datetime import timedelta

    return dt + timedelta(seconds=seconds)
