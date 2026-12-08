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


@pytest.fixture
def fake_engine():
    return _RecordingEngine()


class _RecordingEngine:
    """Test double exposing the FailoverEngine surface plus recording hooks."""

    def __init__(self):
        self.ops = _FakeCoreV1()
        self.ops.pods = {
            "postgres-standby-0": {"labels": {"app": "postgres-failover", "role": "primary"}},
            "postgres-0": {"labels": {"app": "postgres", "role": "standby"}},
            "redis-0": {"labels": {"app": "redis-failover", "role": "primary"}},
            "redis-replica-0": {"labels": {"app": "redis", "role": "slave"}},
        }
        self.redis_commands = []
        self.pg_standby_available = True
        self.run_calls = []
        self._run = None

    def set_engine(self, engine):
        self._run = engine.run

    def run(self, db, reason=""):
        self.run_calls.append((db, reason))
        return self._run(db, reason)


@pytest.fixture
def engine_with_fakes():
    from controller.failover import FailoverEngine
    from controller.probes import PGProbe, RedisProbe
    from controller.state import StateStore

    rec = _RecordingEngine()

    class FakeSql:
        def execute(self, sql):
            return "t"

    class FakeRedis:
        def info(self):
            return {"role": "master"}

        def ping(self):
            return True

    pg_probe = PGProbe(sql_executor=FakeSql())
    redis_probe = RedisProbe(executor=FakeRedis())
    state = StateStore(_FakeCoreV1())

    class FakeOps:
        def __init__(self, parent):
            self.parent = parent
            self.pods = parent.ops.pods

        def mark_primary(self, pod, app_label):
            self.pods[pod]["labels"].update({"app": app_label, "role": "primary"})

        def demote(self, pod):
            labels = self.pods[pod]["labels"]
            labels.pop("app", None)
            labels["role"] = "standby"

        def exec_in_pod(self, pod, cmd, timeout=30):
            rec.redis_commands.append(" ".join(cmd))
            return ""

        def delete_pod(self, pod, grace=1):
            return None

        def get_pod(self, pod):
            return {"phase": "Running", "labels": self.pods[pod]["labels"]}

    engine = FailoverEngine(
        ops=FakeOps(rec),
        pg_probe=pg_probe,
        redis_probe=redis_probe,
        state=state,
        config=None,
        standby_check=lambda db: rec.pg_standby_available if db == "pg" else True,
    )
    rec.set_engine(engine)
    return rec
