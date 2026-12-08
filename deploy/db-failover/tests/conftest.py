import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class _FakeCoreV1:
    """In-memory stand-in for kubernetes.client.CoreV1Api operations."""

    def __init__(self):
        self.configmaps = {}
        self.pods = {}

    def read_namespaced_config_map(self, name, namespace):
        if name not in self.configmaps:
            raise KeyError(f"configmap {namespace}/{name} not found")
        data = self.configmaps[name]

        class _CM:
            pass

        cm = _CM()
        cm.data = data
        return cm

    def patch_namespaced_config_map(self, name, namespace, body):
        self.configmaps.setdefault(name, {}).update(body.get("data", {}))

    def create_namespaced_config_map(self, namespace, body):
        self.configmaps[body["metadata"]["name"]] = dict(body.get("data", {}))

    def patch_namespaced_pod(self, name, namespace, body):
        pod = self.pods.setdefault(name, {"labels": {}})
        labels = pod.setdefault("labels", {})
        for key, value in body.get("metadata", {}).get("labels", {}).items():
            if value is None:
                labels.pop(key, None)
            else:
                labels[key] = value

    def read_namespaced_pod(self, name, namespace):
        pod = self.pods[name]

        class _Pod:
            pass

        p = _Pod()
        p.status = pod.get("status")
        p.metadata = type("M", (), {"labels": pod.get("labels", {})})()
        return p


class _FakeCoordinationV1:
    """In-memory stand-in for CoordinationV1Api Lease operations."""

    def __init__(self):
        self.leases = {}

    def read_namespaced_lease(self, name, namespace):
        if name not in self.leases:
            raise KeyError(f"lease {namespace}/{name} not found")
        spec = self.leases[name]

        class _Lease:
            pass

        lease = _Lease()
        lease.spec = type("S", (), dict(spec))()
        return lease

    def create_namespaced_lease(self, namespace, body):
        self.leases[body["metadata"]["name"]] = dict(body["spec"])

    def patch_namespaced_lease(self, name, namespace, body):
        self.leases.setdefault(name, {}).update(body.get("spec", {}))


@pytest.fixture
def fake_core_v1():
    return _FakeCoreV1()


@pytest.fixture
def fake_coordination_v1():
    return _FakeCoordinationV1()
