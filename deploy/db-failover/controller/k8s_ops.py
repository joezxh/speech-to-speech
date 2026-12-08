class K8sOps:
    def __init__(self, client, namespace: str = "db"):
        self.client = client
        self.namespace = namespace

    def _patch_labels(self, pod: str, labels: dict) -> None:
        self.client.patch_namespaced_pod(
            pod, self.namespace, {"metadata": {"labels": labels}}
        )

    def mark_primary(self, pod: str, app_label: str) -> None:
        self._patch_labels(pod, {"app": app_label, "role": "primary"})

    def demote(self, pod: str) -> None:
        # Delete failover labels first so the VIP Service stops matching,
        # then mark as standby. Ordering matters to avoid dual endpoints.
        self._patch_labels(pod, {"app": None, "role": None})
        self._patch_labels(pod, {"role": "standby"})

    def get_pod(self, pod: str) -> dict:
        p = self.client.read_namespaced_pod(pod, self.namespace)
        return {
            "phase": getattr(p.status, "phase", None),
            "conditions": getattr(p.status, "conditions", None),
            "labels": getattr(p.metadata, "labels", {}),
        }

    def is_node_ready(self, pod: str) -> bool:
        # Node readiness is checked by the caller via conditions/watch;
        # keep a simple hook here for test injection.
        info = self.get_pod(pod)
        for c in info.get("conditions") or []:
            if getattr(c, "type", None) == "Ready":
                return getattr(c, "status", "False") == "True"
        return info.get("phase") == "Running"
