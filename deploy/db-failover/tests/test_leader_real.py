from datetime import datetime, timedelta, timezone
from controller.leader import LeaderElector


class ApiException(Exception):
    def __init__(self, status):
        self.status = status


class MockCoord:
    def __init__(self):
        self.leases = {}
        self._obj = None

    def read_namespaced_lease(self, name, namespace):
        if name not in self.leases:
            raise ApiException(status=404)
        spec = self.leases[name]
        obj = type("L", (), {})()
        obj.spec = type("S", (), dict(spec))()
        obj.metadata = type("M", (), {"resource_version": spec.get("_rv", "1")})()
        return obj

    def create_namespaced_lease(self, namespace, body):
        if "db-failover-controller" in self.leases:
            raise ApiException(status=409)
        spec = dict(body["spec"])
        spec["_rv"] = "1"
        self.leases["db-failover-controller"] = spec

    def patch_namespaced_lease(self, name, namespace, body):
        self.leases.setdefault(name, {}).update(body["spec"])


def _now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def test_acquire_creates_lease_on_404():
    coord = MockCoord()
    elector = LeaderElector(coord, identity="pod-a")
    assert elector.acquire() is True
    assert "db-failover-controller" in coord.leases


def test_expired_lease_can_be_taken_over():
    coord = MockCoord()
    old_time = (datetime.now(timezone.utc) - timedelta(seconds=60)).isoformat().replace("+00:00", "Z")
    coord.leases["db-failover-controller"] = {
        "holderIdentity": "dead-pod",
        "renewTime": old_time,
        "leaseDurationSeconds": 15,
        "renewDeadlineSeconds": 10,
        "retryPeriodSeconds": 2,
        "_rv": "1",
    }
    elector = LeaderElector(coord, identity="pod-b")
    assert elector.acquire() is True
    assert coord.leases["db-failover-controller"]["holderIdentity"] == "pod-b"


def test_fresh_lease_not_taken_over():
    coord = MockCoord()
    coord.leases["db-failover-controller"] = {
        "holderIdentity": "live-pod",
        "renewTime": _now(),
        "leaseDurationSeconds": 15,
        "renewDeadlineSeconds": 10,
        "retryPeriodSeconds": 2,
        "_rv": "1",
    }
    elector = LeaderElector(coord, identity="pod-b")
    assert elector.acquire() is False


def test_camelcase_fields_in_spec():
    coord = MockCoord()
    elector = LeaderElector(coord, identity="pod-a")
    elector.acquire()
    spec = coord.leases["db-failover-controller"]
    assert "holderIdentity" in spec
    assert "renewTime" in spec
    assert "_holder_identity" not in spec
