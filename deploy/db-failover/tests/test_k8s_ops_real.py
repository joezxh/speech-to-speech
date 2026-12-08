from controller.k8s_ops import K8sOps


class MockStream:
    """Stands in for kubernetes.stream.stream function."""

    def __init__(self, output="ok"):
        self.output = output
        self.calls = []

    def __call__(self, api_method, *args, **kwargs):
        self.calls.append((args, kwargs))
        return self.output


class MockCoreV1:
    def __init__(self):
        self.deleted = []
        self.pod_node = {}
        self.node_conditions = {}
        self.connect_get_namespaced_pod_exec = object()

    def delete_namespaced_pod(self, name, namespace, grace_period_seconds=1, **kwargs):
        self.deleted.append((name, namespace, grace_period_seconds))

    def read_namespaced_pod(self, name, namespace):
        node = self.pod_node.get(name, "node-1")

        class _Pod:
            pass

        p = _Pod()
        p.metadata = type("M", (), {"labels": {}, "name": name})()
        p.metadata.node_name = node
        p.spec = type("S", (), {"node_name": node})()
        p.status = type("St", (), {"phase": "Running"})()
        return p

    def read_namespaced_node(self, name, **kwargs):
        conditions = self.node_conditions.get(name, [])
        n = type("N", (), {})()
        n.status = type("St", (), {"conditions": conditions})()
        return n


def test_exec_in_pod_calls_k8s_stream():
    core = MockCoreV1()
    streamer = MockStream(output="SHUTDOWN done")
    ops = K8sOps(core, namespace="db", streamer=streamer)
    out = ops.exec_in_pod("redis-0", ["sh", "-c", "echo hi"], timeout=30)
    assert out == "SHUTDOWN done"
    assert len(streamer.calls) == 1
    args, kwargs = streamer.calls[0]
    assert kwargs.get("command") == ["sh", "-c", "echo hi"]
    assert kwargs.get("_request_timeout") == 30


def test_delete_pod_uses_grace_period():
    core = MockCoreV1()
    ops = K8sOps(core, namespace="db")
    ops.delete_pod("postgres-standby-0", grace=1)
    assert core.deleted == [("postgres-standby-0", "db", 1)]


def test_is_node_ready_checks_node_not_pod():
    core = MockCoreV1()
    core.pod_node["postgres-0"] = "node-bad"
    ready = type("C", (), {"type": "Ready", "status": "False"})()
    core.node_conditions["node-bad"] = [ready]

    class NodeClient:
        def read_namespaced_node(self, name, **kwargs):
            return core.read_namespaced_node(name, **kwargs)

    ops = K8sOps(core, namespace="db", node_client=NodeClient())
    assert ops.is_node_ready("postgres-0") is False
