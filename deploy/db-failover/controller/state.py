from dataclasses import asdict, dataclass, fields

CONFIGMAP_NAME = "db-failover-state"


@dataclass
class FailoverState:
    pg_primary: str = ""
    redis_primary: str = ""
    last_switch_ts: str = ""
    reason: str = ""


def _is_not_found(exc) -> bool:
    # Real kubernetes client raises ApiException(404); fakes use KeyError.
    return isinstance(exc, KeyError) or getattr(exc, "status", None) == 404


class StateStore:
    def __init__(self, client, namespace: str = "db"):
        self.client = client
        self.namespace = namespace

    def load(self) -> FailoverState:
        try:
            cm = self.client.read_namespaced_config_map(CONFIGMAP_NAME, self.namespace)
            data = cm.data or {}
        except Exception as exc:
            if _is_not_found(exc):
                return FailoverState()
            raise
        valid = {f.name for f in fields(FailoverState)}
        return FailoverState(**{k: v for k, v in data.items() if k in valid})

    def save(self, state: FailoverState) -> None:
        body = {"data": asdict(state)}
        try:
            self.client.patch_namespaced_config_map(CONFIGMAP_NAME, self.namespace, body)
        except Exception as exc:
            if not _is_not_found(exc):
                raise
            self.client.create_namespaced_config_map(
                self.namespace,
                {"metadata": {"name": CONFIGMAP_NAME}, "data": asdict(state)},
            )
