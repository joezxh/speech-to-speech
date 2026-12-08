from controller.state import StateStore, FailoverState


class ApiException(Exception):
    def __init__(self, status):
        self.status = status


class MockCore:
    def __init__(self, patch_error=None, read_error=None):
        self.patch_error = patch_error
        self.read_error = read_error
        self.created = []

    def read_namespaced_config_map(self, name, namespace):
        if self.read_error:
            raise self.read_error
        cm = type("CM", (), {})()
        cm.data = {"pg_primary": "postgres-0"}
        return cm

    def patch_namespaced_config_map(self, name, namespace, body):
        if self.patch_error:
            raise self.patch_error

    def create_namespaced_config_map(self, namespace, body):
        self.created.append(body)


def test_404_patch_falls_back_to_create():
    core = MockCore(patch_error=ApiException(status=404))
    store = StateStore(core)
    store.save(FailoverState(pg_primary="postgres-0"))
    assert len(core.created) == 1


def test_403_patch_propagates():
    core = MockCore(patch_error=ApiException(status=403))
    store = StateStore(core)
    try:
        store.save(FailoverState(pg_primary="postgres-0"))
        assert False, "403 should propagate"
    except ApiException:
        assert core.created == []


def test_read_error_propagates():
    core = MockCore(read_error=ApiException(status=500))
    store = StateStore(core)
    try:
        store.load()
        assert False, "500 should propagate"
    except ApiException:
        pass
