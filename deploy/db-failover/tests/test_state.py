from controller.state import StateStore, FailoverState


def test_load_and_save_roundtrip(fake_core_v1):
    store = StateStore(fake_core_v1, namespace="db")
    state = FailoverState(
        pg_primary="postgres-standby-0",
        redis_primary="redis-0",
        last_switch_ts="2026-12-09T00:00:00Z",
        reason="init",
    )
    store.save(state)
    assert store.load() == state
