from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class FailoverResult:
    success: bool
    new_primary: str = ""
    steps: list = field(default_factory=list)


class FailoverEngine:
    DEFAULT = {
        "pg": ("postgres-standby-0", "postgres-0", "postgres-failover"),
        "redis": ("redis-0", "redis-replica-0", "redis-failover"),
    }

    def __init__(
        self, ops, pg_probe, redis_probe, state, config=None,
        standby_check=None, sql_client=None,
    ):
        self.ops = ops
        self.pg_probe = pg_probe
        self.redis_probe = redis_probe
        self.state = state
        self.config = config
        self.standby_check = standby_check
        self.sql_client = sql_client

    def _primary_standby(self, db: str):
        # Read current primary from persisted state so repeated failovers
        # target the right pods (I5). Fall back to known defaults.
        try:
            current = self.state.load()
        except Exception:
            current = None
        primary = getattr(current, "pg_primary" if db == "pg" else "redis_primary", "") if current else ""
        default_primary, default_standby, app_label = self.DEFAULT[db]
        if not primary:
            primary = default_primary
        standby = default_standby if primary == default_primary else default_primary
        return primary, standby, app_label

    def _standby_ok(self, db: str, standby: str) -> bool:
        if self.standby_check is not None:
            return self.standby_check(db)
        pod = self.ops.get_pod(standby)
        if pod.get("phase") != "Running" or not self.ops.is_node_ready(standby):
            return False
        probe = self.pg_probe if db == "pg" else self.redis_probe
        check = probe.is_standby if db == "pg" else probe.is_slave
        try:
            return bool(check(standby))
        except Exception:
            return False

    def _fence(self, old_pod: str, db: str) -> None:
        # Best-effort stop of the old primary; no STONITH, failures are
        # non-fatal by design. PG and Redis need different commands (I1).
        try:
            if db == "pg":
                cmd = ["sh", "-c", 'pg_ctl -m fast -D "$PGDATA" stop']
            else:
                cmd = ["sh", "-c", 'redis-cli -a "$REDIS_PASSWORD" --no-auth-warning SHUTDOWN NOSAVE']
            self.ops.exec_in_pod(old_pod, cmd, timeout=30)
        except Exception:
            pass
        try:
            self.ops.delete_pod(old_pod, grace=1)
        except Exception:
            pass

    def _promote(self, db: str, standby: str) -> None:
        if db == "pg":
            # TCP connect to the standby Pod IP with credentials (I2); the
            # sql_client is injected in production and faked in tests.
            if self.sql_client is not None:
                self.sql_client.promote(standby)
            else:
                self.ops.exec_in_pod(
                    standby,
                    ["sh", "-c", "psql -U postgres -c 'select pg_promote()'"],
                    timeout=30,
                )
        else:
            self.ops.exec_in_pod(
                standby,
                ["sh", "-c", "redis-cli -a \"$REDIS_PASSWORD\" --no-auth-warning REPLICAOF NO ONE"],
                timeout=30,
            )

    def run(self, db: str, reason: str = "") -> FailoverResult:
        result = FailoverResult(success=False)
        if db not in self.DEFAULT:
            return result

        old, standby, app_label = self._primary_standby(db)

        # 1. confirm standby available
        if not self._standby_ok(db, standby):
            result.steps.append("confirm_standby")
            return result
        result.steps.append("confirm_standby")

        # 2. fence old primary
        self._fence(old, db)
        result.steps.append("fence")

        # 3. promote standby
        self._promote(db, standby)
        result.steps.append("promote")

        # 4. promoted marker (PG only, $PGDATA-relative — I4)
        if db == "pg":
            self.ops.exec_in_pod(
                standby, ["sh", "-c", 'touch "$PGDATA/promoted"'], timeout=30
            )
            result.steps.append("write_promoted_marker")

        # 5. switch labels
        self.ops.mark_primary(standby, app_label)
        result.steps.append("mark_primary")
        self.ops.demote(old)
        result.steps.append("demote_old")

        # 6. persist state
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        current = self.state.load()
        if db == "pg":
            current.pg_primary = standby
        else:
            current.redis_primary = standby
        current.last_switch_ts = now
        current.reason = reason
        self.state.save(current)
        result.steps.append("save_state")

        result.success = True
        result.new_primary = standby
        return result
