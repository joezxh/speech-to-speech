import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class _FakeCoreV1:
    """In-memory stand-in for kubernetes.client.CoreV1Api ConfigMap operations."""

    def __init__(self):
        self.configmaps = {}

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


@pytest.fixture
def fake_core_v1():
    return _FakeCoreV1()
