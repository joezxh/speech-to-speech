import logging
import os
import time
from datetime import datetime, timezone

from controller.config import Config
from controller.failover import FailoverEngine
from controller.k8s_ops import K8sOps
from controller.leader import LeaderElector
from controller.probes import PGProbe, RedisProbe
from controller.state import StateStore

log = logging.getLogger("db-failover")


def _parse_ts(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


def collect_probes(db, pod_ip, probe) -> bool:
    """A primary is healthy only if it is reachable AND still holds the primary role."""
    try:
        if not probe.is_alive(pod_ip):
            return False
        return probe.is_primary(pod_ip) if db == "pg" else probe.is_master(pod_ip)
    except Exception:
        return False


def should_trigger_failover(history, threshold, last_switch_seconds_ago=None, cooldown=None,
                            last_switch_ts=None):
    if len(history) < threshold or any(history[-threshold:]):
        return False
    if cooldown:
        if last_switch_ts:
            parsed = _parse_ts(last_switch_ts)
            if parsed and (datetime.now(timezone.utc) - parsed).total_seconds() < cooldown:
                return False
        if last_switch_seconds_ago is not None and last_switch_seconds_ago < cooldown:
            return False
    return True


def run_probe_cycle(engine, is_leader, history, threshold):
    if not is_leader:
        return
    if should_trigger_failover(history, threshold):
        for db in ("pg", "redis"):
            try:
                engine.run(db, reason="probe_failed")
            except Exception:
                log.exception("failover failed for %s", db)


def _pod_ip(ops, pod):
    info = ops.get_pod(pod)
    return info.get("ip") or info.get("pod_ip") or pod


def main():
    logging.basicConfig(level=logging.INFO)
    config = Config.from_env()
    identity = os.getenv("POD_NAME")
    if not identity:
        log.error("POD_NAME is required for leader identity; refusing to start")
        return

    try:
        from kubernetes import client as k8s_client, config as k8s_config

        k8s_config.load_incluster_config()
        core = k8s_client.CoreV1Api()
        coord = k8s_client.CoordinationV1Api()
    except Exception:
        log.exception("failed to load in-cluster kubernetes config")
        return

    from controller.executors import build_pg_executor, build_redis_executor

    leader = LeaderElector(coord, config, identity=identity, namespace=config.namespace)
    ops = K8sOps(core, namespace=config.namespace)
    state = StateStore(core, namespace=config.namespace)

    pg_factory = lambda ip: build_pg_executor(ip, timeout=config.promote_timeout)
    redis_factory = lambda ip: build_redis_executor(ip)
    pg_probe = PGProbe(config=config, executor_factory=pg_factory)
    redis_probe = RedisProbe(config=config, executor_factory=redis_factory)

    class TCPPromoter:
        def promote(self, pod_ip):
            return build_pg_executor(pod_ip, timeout=config.promote_timeout).execute(
                "SELECT pg_promote()"
            )

    engine = FailoverEngine(
        ops, pg_probe, redis_probe, state, config, sql_client=TCPPromoter()
    )

    history = {"pg": [], "redis": []}
    while True:
        try:
            is_leader = leader.acquire() if not leader.is_leader() else leader.renew()
            if is_leader:
                current = state.load()
                checks = [
                    ("pg", current.pg_primary, pg_probe),
                    ("redis", current.redis_primary, redis_probe),
                ]
                for db, primary_pod, probe in checks:
                    if not primary_pod:
                        continue
                    healthy = collect_probes(db, _pod_ip(ops, primary_pod), probe)
                    hist = history[db]
                    hist.append(healthy)
                    del hist[:-config.failure_threshold]
                    if should_trigger_failover(
                        hist, config.failure_threshold,
                        cooldown=config.switch_cooldown,
                        last_switch_ts=current.last_switch_ts,
                    ):
                        log.warning("triggering failover for %s", db)
                        engine.run(db, reason="probe_failed")
                        hist.clear()
        except Exception:
            log.exception("probe cycle error")
        time.sleep(config.probe_interval)


if __name__ == "__main__":
    main()
