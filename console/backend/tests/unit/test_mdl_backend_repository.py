"""mdl_backend 控制台私有字段的 JSON 输出契约（TDD RED → GREEN）。"""

from __future__ import annotations

from app.models.mdl_registry import MdlBackend
from app.repositories import mdl_registry_repository as repo


def test_backend_json_includes_console_fields(db_session):
    """backend_json 必须把新增的 5 个控制台字段以 camelCase 输出，供后端管理 API 消费。"""
    row = MdlBackend(
        backend_name="stt.demo", kind="stt", display_name="演示后端",
        description="一句话", notes="备注", status="implemented", doc_url=None,
    )
    db_session.add(row)
    db_session.commit()

    data = repo.backend_json(row)

    assert data["displayName"] == "演示后端"
    assert data["description"] == "一句话"
    assert data["notes"] == "备注"
    assert data["status"] == "implemented"
    assert data["docUrl"] is None
