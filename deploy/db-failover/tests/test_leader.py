from controller.leader import LeaderElector


def test_only_one_leader_acquires(fake_coordination_v1):
    a = LeaderElector(fake_coordination_v1, identity="pod-a")
    b = LeaderElector(fake_coordination_v1, identity="pod-b")
    assert a.acquire() is True
    assert b.acquire() is False
    assert a.is_leader() is True
    assert b.is_leader() is False


def test_lease_params_match_spec(fake_coordination_v1):
    elector = LeaderElector(fake_coordination_v1, identity="pod-a")
    elector.acquire()
    lease = fake_coordination_v1.leases["db-failover-controller"]
    assert lease["leaseDurationSeconds"] == 15
    assert lease["renewDeadlineSeconds"] == 10
    assert lease["retryPeriodSeconds"] == 2
