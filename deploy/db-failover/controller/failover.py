from dataclasses import dataclass, field


@dataclass
class FailoverResult:
    success: bool
    new_primary: str = ""
    steps: list = field(default_factory=list)


class FailoverEngine:
    PG_PRIMARY = "postgres-standby-0"
    PG_STANDBY = "postgres-0"
    REDIS_PRIMARY = "redis-0"
    REDIS_STANDBY = "redis-replica-0"

    def __init__(self, ops, pg_probe, redis_probe, state, config=None, standby_check=None):
        self.ops = ops
        self.pg_probe = pg_probe
        self.redis_probe = redis_probe
        self.state = state
        self.config = config
        self.standby_check = standby_check

    def _standby_ok(self, db: str) -> bool:
        if self.standby_check is not None:
            return self.standby_check(db)
        return True

    def _fence(self, old_pod: str) -> None:
        # Best-effort: try to stop the old primary, then delete the Pod.
        # Failures are non-fatal (no STONITH in this design).
        try:
            self.ops.exec_in_pod(
                old_pod,
                ["sh", "-c", "redis-cli -a \"$REDIS_PASSWORD\" --no-auth-warning SHUTDOWN NOSAVE"],
                timeout=30,
            )
        except Exception:
            pass
        try:
            self.ops.delete_pod(old_pod, grace=1)
        except Exception:
            pass

    def run(self, db: str, reason: str = "") -> FailoverResult:
        result = FailoverResult(success=False)

        if db == "pg":
            old, standby, app_label = self.PG_PRIMARY, self.PG_STANDBY, "postgres-failover"
        elif db == "redis":
            old, standby, app_label = self.REDIS_PRIMARY, self.REDIS_STANDBY, "redis-failover"
        else:
            return result

        # 1. confirm standby is available
        if not self._standby_ok(db):
            result.steps.append("confirm_standby")
            return result
        result.steps.append("confirm_standby")

        # 2. fence old primary
        self._fence(old)
        result.steps.append("fence")

        # 3. promote
        if db == "pg":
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
        result.steps.append("promote")

        # 4. write promoted marker (PG only, guards basebackup init container)
        if db == "pg":
            self.ops.exec_in_pod(
                standby,
                ["sh", "-c", "touch /var/lib/postgresql/data/pgdata/promoted"],
                timeout=30,
            )
            result.steps.append("write_promoted_marker")

        # 5. mark new primary, demote old
        self.ops.mark_primary(standby, app_label)
        result.steps.append("mark_primary")
        self.ops.demote(old)
        result.steps.append("demote_old")

        # 6. persist state
        from datetime import datetime, timezone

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
