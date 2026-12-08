import logging
import time

from controller.config import Config
from controller.failover import FailoverEngine
from controller.k8s_ops import K8sOps
from controller.leader import LeaderElector
from controller.probes import PGProbe, RedisProbe
from controller.state import StateStore

log = logging.getLogger("db-failover")


def should_trigger_failover(history, threshold, last_switch_seconds_ago=None, cooldown=None):
    if len(history) < threshold or any(history[-threshold:]):
        return False
    if cooldown and last_switch_seconds_ago is not None and last_switch_seconds_ago < cooldown:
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


def main():
    logging.basicConfig(level=logging.INFO)
    config = Config.from_env()
    try:
        from kubernetes import client as k8s_client, config as k8s_config

        k8s_config.load_incluster_config()
        core = k8s_client.CoreV1Api()
        coord = k8s_client.CoordinationV1Api()
    except Exception:
        log.exception("failed to load in-cluster kubernetes config")
        return

    identity = config.redis_vip  # stable per-pod identity from env in real deploy
    import os

    identity = os.getenv("POD_NAME", identity)
    leader = LeaderElector(coord, config, identity=identity, namespace=config.namespace)
    ops = K8sOps(core, namespace=config.namespace)
    state = StateStore(core, namespace=config.namespace)
    pg_probe = PGProbe(config=config)
    redis_probe = RedisProbe(config=config)
    engine = FailoverEngine(ops, pg_probe, redis_probe, state, config)

    history = []
    while True:
        try:
            is_leader = leader.acquire() if not leader.is_leader() else leader.renew()
            if is_leader:
                # Real probes are wired via k8s exec; placeholder history until
                # probe results are collected from the database endpoints.
                history.append(False)
                history = history[-config.failure_threshold:]
                run_probe_cycle(engine, is_leader, history, config.failure_threshold)
        except Exception:
            log.exception("probe cycle error")
        time.sleep(config.probe_interval)


if __name__ == "__main__":
    main()
