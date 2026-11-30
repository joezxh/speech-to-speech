"""Task 1: list_bas_machines 分页切片（TDD）。"""
from __future__ import annotations

from app.models.bas_machine import BasMachine
from app.repositories.bas_machine_repository import BasMachineRepository
from app.services.bas_machine_service import list_bas_machines


def _seed(db, count: int) -> None:
    repo = BasMachineRepository(db)
    for i in range(count):
        repo.create(
            row=BasMachine(
                machine_id=f"node-{i:02d}",
                cluster_id="c01" if i % 2 else "c02",
                state="pending_register",
                registry_mode="manual",
                platform="gpu",
            )
        )


def test_default_page_size_zero_returns_all(db_session):
    """page_size=0 → 全量，兼容既有。"""
    _seed(db_session, 8)
    items, total = list_bas_machines(db_session)
    assert len(items) == 8
    assert total == 8


def test_pagination_slices_in_machine_id_order(db_session):
    """8 台机器，page=2, page_size=3 → 返回 index 3:6，按 machine_id 升序。"""
    _seed(db_session, 8)
    page1, total1 = list_bas_machines(db_session, page=1, page_size=3)
    page2, total2 = list_bas_machines(db_session, page=2, page_size=3)
    page3, total3 = list_bas_machines(db_session, page=3, page_size=3)
    assert total1 == total2 == total3 == 8
    assert [m.machineId for m in page1] == ["node-00", "node-01", "node-02"]
    assert [m.machineId for m in page2] == ["node-03", "node-04", "node-05"]
    assert [m.machineId for m in page3] == ["node-06", "node-07"]
    assert len(page1) == 3 and len(page2) == 3 and len(page3) == 2


def test_page_clamped_below_one(db_session):
    """page<=0 → 1。"""
    _seed(db_session, 8)
    p0, _ = list_bas_machines(db_session, page=0, page_size=3)
    p_neg, _ = list_bas_machines(db_session, page=-5, page_size=3)
    assert [m.machineId for m in p0] == ["node-00", "node-01", "node-02"]
    assert [m.machineId for m in p_neg] == ["node-00", "node-01", "node-02"]


def test_page_size_clamped_bounds(db_session):
    """page_size<0 → 0（回退全量）；page_size>100 → 100。"""
    _seed(db_session, 8)
    p_neg, _ = list_bas_machines(db_session, page_size=-3)
    assert len(p_neg) == 8  # 回退全量
    big, _ = list_bas_machines(db_session, page_size=200)
    assert len(big) == 8  # 8 < 100，全部


def test_page_size_exceeds_total_returns_all(db_session):
    """8 台机器，page_size=20 → 返回全部。"""
    _seed(db_session, 8)
    result, total = list_bas_machines(db_session, page=1, page_size=20)
    assert len(result) == 8
    assert total == 8
    assert [m.machineId for m in result][:3] == ["node-00", "node-01", "node-02"]


def test_cluster_filter_still_works_with_pagination(db_session):
    """cluster 过滤后再分页，排序 + 过滤组合正确。"""
    _seed(db_session, 8)  # 4 in c01, 4 in c02
    c01, total = list_bas_machines(db_session, cluster="c01", page=1, page_size=2)
    assert len(c01) == 2
    assert total == 4
    assert all(m.clusterId == "c01" for m in c01)
