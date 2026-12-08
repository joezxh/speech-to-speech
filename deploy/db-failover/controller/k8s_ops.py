class K8sOps:
    def __init__(self, client, namespace: str = "db", streamer=None, node_client=None):
        self.client = client
        self.namespace = namespace
        self._streamer = streamer
        self._node_client = node_client or client

    def _get_streamer(self):
        if self._streamer is not None:
            return self._streamer
        from kubernetes.stream import stream

        return stream

    def _patch_labels(self, pod: str, labels: dict) -> None:
        self.client.patch_namespaced_pod(
            pod, self.namespace, {"metadata": {"labels": labels}}
        )

    def mark_primary(self, pod: str, app_label: str) -> None:
        self._patch_labels(pod, {"app": app_label, "role": "primary"})

    def demote(self, pod: str) -> None:
        self._patch_labels(pod, {"app": None, "role": None})
        self._patch_labels(pod, {"role": "standby"})

    def get_pod(self, pod: str) -> dict:
        p = self.client.read_namespaced_pod(pod, self.namespace)
        return {
            "phase": getattr(p.status, "phase", None),
            "conditions": getattr(p.status, "conditions", None),
            "labels": getattr(p.metadata, "labels", {}),
            "node": getattr(getattr(p, "spec", None), "node_name", None),
        }

    def exec_in_pod(self, pod: str, cmd: list, timeout: int = 30) -> str:
        streamer = self._get_streamer()
        return streamer(
            self.client.connect_get_namespaced_pod_exec,
            pod,
            self.namespace,
            command=cmd,
            stderr=True,
            stdin=False,
            stdout=True,
            tty=False,
            _request_timeout=timeout,
        )

    def delete_pod(self, pod: str, grace: int = 1) -> None:
        self.client.delete_namespaced_pod(
            pod, self.namespace, grace_period_seconds=grace
        )

    def is_node_ready(self, pod: str) -> bool:
        node = self.get_pod(pod).get("node")
        if not node:
            return False
        n = self._node_client.read_namespaced_node(node)
        for c in getattr(getattr(n, "status", None), "conditions", []) or []:
            if getattr(c, "type", None) == "Ready":
                return getattr(c, "status", "False") == "True"
        return False

    def watch_pods(self, callback) -> None:
        from kubernetes.watch import Watch

        for event in Watch().stream(
            self.client.list_namespaced_pod, namespace=self.namespace
        ):
            callback(event)
