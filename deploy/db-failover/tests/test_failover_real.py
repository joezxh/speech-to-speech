from controller.failover import FailoverEngine
from controller.state import FailoverState, StateStore


class MockOps:
    def __init__(self):
        self.exec_calls = []
        self.deleted = []
        self.marked = []
        self.demoted = []
        self.pods = {
            "postgres-standby-0": {"phase": "Running", "node": "node-1"},
            "postgres-0": {"phase": "Running", "node": "node-2"},
            "redis-0": {"phase": "Running", "node": "node-1"},
            "redis-replica-0": {"phase": "Running", "node": "node-2"},
        }

    def exec_in_pod(self, pod, cmd, timeout=30):
        self.exec_calls.append((pod, cmd))
        return ""

    def delete_pod(self, pod, grace=1):
        self.deleted.append(pod)

    def mark_primary(self, pod, app_label):
        self.marked.append((pod, app_label))

    def demote(self, pod):
        self.demoted.append(pod)

    def get_pod(self, pod):
        return self.pods.get(pod, {"phase": "Pending"})

    def is_node_ready(self, pod):
        return True


class MockProbe:
    def __init__(self, standby_ok=True):
        self.standby_ok = standby_ok

    def is_standby(self, pod_ip):
        return self.standby_ok

    def is_slave(self, pod_ip):
        return self.standby_ok


class MockSql:
    def __init__(self):
        self.promote_calls = []

    def promote(self, pod_ip):
        self.promote_calls.append(pod_ip)
        return True


def _engine(ops=None, pg_probe=None, redis_probe=None, sql=None, state=None):
    core = type("C", (), {"configmaps": {}})()
    core.read_namespaced_config_map = lambda name, ns: (_ for _ in ()).throw(KeyError())
    core.patch_namespaced_config_map = lambda name, ns, body: None
    core.create_namespaced_config_map = lambda ns, body: None
    st = state or StateStore(core)
    return FailoverEngine(
        ops=ops or MockOps(),
        pg_probe=pg_probe or MockProbe(),
        redis_probe=redis_probe or MockProbe(),
        state=st,
        sql_client=sql or MockSql(),
    )


def test_fencing_pg_uses_pg_ctl_not_redis_shutdown():
    ops = MockOps()
    engine = _engine(ops=ops)
    engine.run("pg", reason="probe_failed")
    all_cmds = " ".join(" ".join(c) for _, c in ops.exec_calls)
    assert "pg_ctl" in all_cmds
    assert "SHUTDOWN NOSAVE" not in all_cmds


def test_pg_promote_uses_tcp_ip_not_exec_socket():
    sql = MockSql()
    ops = MockOps()
    engine = _engine(ops=ops, sql=sql)
    engine.run("pg", reason="probe_failed")
    assert len(sql.promote_calls) == 1
    assert not any("pg_promote" in " ".join(c) for _, c in ops.exec_calls)


def test_promoted_marker_uses_pgdata_variable():
    ops = MockOps()
    engine = _engine(ops=ops)
    engine.run("pg", reason="probe_failed")
    marker_cmds = [c for _, c in ops.exec_calls if "promoted" in " ".join(c)]
    assert marker_cmds
    assert any("$PGDATA/promoted" in " ".join(c) for c in marker_cmds)


def test_second_failover_uses_state_primary():
    ops = MockOps()
    core = type("C", (), {})()
    st = StateStore(core)
    st.load = lambda: FailoverState(
        pg_primary="postgres-0", redis_primary="redis-replica-0",
        last_switch_ts="", reason="",
    )
    st.save = lambda state: None
    engine = _engine(ops=ops, state=st)
    engine.run("pg", reason="second")
    # current primary is postgres-0, so fence it and promote the other one
    assert "postgres-0" in ops.deleted
    assert ("postgres-standby-0", "postgres-failover") in ops.marked


def test_abort_if_standby_pod_not_running():
    ops = MockOps()
    ops.pods["postgres-0"] = {"phase": "Pending"}
    engine = _engine(ops=ops)
    result = engine.run("pg", reason="probe_failed")
    assert result.success is False
