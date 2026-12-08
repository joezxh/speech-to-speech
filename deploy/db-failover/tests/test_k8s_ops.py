from controller.k8s_ops import K8sOps


def test_demote_removes_failover_label(fake_core_v1):
    fake_core_v1.pods["postgres-0"] = {"labels": {"app": "postgres-failover", "role": "primary"}}
    ops = K8sOps(fake_core_v1, namespace="db")
    ops.demote("postgres-0")
    labels = fake_core_v1.pods["postgres-0"]["labels"]
    assert "app" not in labels
    assert labels["role"] == "standby"


def test_mark_primary_sets_both_labels(fake_core_v1):
    fake_core_v1.pods["postgres-0"] = {"labels": {}}
    ops = K8sOps(fake_core_v1, namespace="db")
    ops.mark_primary("postgres-0", "postgres-failover")
    assert fake_core_v1.pods["postgres-0"]["labels"] == {
        "app": "postgres-failover", "role": "primary"}
