import yaml
from pathlib import Path

M = Path(__file__).parents[1] / "manifests"


def load(name):
    return list(yaml.safe_load_all((M / name).read_text()))


def test_rbac_has_exec_permission():
    docs = load("rbac.yaml")
    role = next(d for d in docs if d["kind"] == "Role")
    rules = role["rules"]
    assert any(
        "pods/exec" in r.get("resources", []) and "create" in r["verbs"] for r in rules
    )


def test_deployment_has_two_replicas():
    d = load("deployment.yaml")[0]
    assert d["spec"]["replicas"] == 2


def test_deployment_injects_db_credentials():
    d = load("deployment.yaml")[0]
    env = d["spec"]["template"]["spec"]["containers"][0]["env"]
    secret_names = {
        e["valueFrom"]["secretKeyRef"]["name"]
        for e in env if "valueFrom" in e and "secretKeyRef" in e["valueFrom"]
    }
    assert "postgres-secret" in secret_names
    assert "redis-secret" in secret_names


def test_configmaps_have_all_params():
    docs = load("configmaps.yaml")
    cfg = next(d for d in docs if d["metadata"]["name"] == "db-failover-config")["data"]
    for key in [
        "probe_interval", "failure_threshold", "node_not_ready_grace",
        "promote_timeout", "switch_cooldown", "lease_duration",
        "renew_deadline", "retry_period",
    ]:
        assert key in cfg


def test_service_selectors_use_failover_labels():
    docs = load("service-selectors.yaml")
    pg = next(d for d in docs if d["metadata"]["name"] == "postgres")
    redis = next(d for d in docs if d["metadata"]["name"] == "redis-vip")
    assert pg["spec"]["selector"] == {"app": "postgres-failover", "role": "primary"}
    assert redis["spec"]["selector"] == {"app": "redis-failover", "role": "primary"}
