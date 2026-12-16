"""mdl_backend 控制台私有字段的 JSON 输出契约（TDD RED → GREEN）。"""

from __future__ import annotations

import pytest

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


def _add_backend(db, key, *, source="builtin_seed", **kwargs):
    row = MdlBackend(backend_name=key, source=source, **kwargs)
    db.add(row)
    db.flush()
    return row


def test_create_backend_rejects_duplicate_name(db_session):
    """重复 backend_name 必须抛 duplicate，不能靠唯一约束在 commit 时才炸。"""
    _add_backend(db_session, "llm.dup")

    with pytest.raises(ValueError, match="duplicate"):
        repo.create_backend(db_session, {"backendName": "llm.dup", "kind": "llm"})


def test_create_backend_prepends_kind_prefix(db_session):
    """未带点号的后端名按 kind 自动补前缀，与卡片 upsert 行为一致。"""
    row = repo.create_backend(db_session, {"backendName": "my-llm", "kind": "llm"})
    assert row.backend_name == "llm.my-llm"
    assert row.source == "user"


def test_update_backend_readonly_sync_fields_by_source(db_session):
    """种子行仅私有字段可改；显式带同步字段报 readonly_fields；user 行全字段可改。"""
    seed = _add_backend(db_session, "stt.seed", config_prefix="old")
    with pytest.raises(ValueError, match="readonly_fields"):
        repo.update_backend(db_session, "stt.seed", {"configPrefix": "new"})
    assert repo.update_backend(db_session, "stt.seed", {"notes": "控制台备注"}).notes == "控制台备注"
    assert seed.config_prefix == "old"

    user = _add_backend(db_session, "stt.user", source="user", config_prefix="old")
    repo.update_backend(db_session, "stt.user", {"configPrefix": "new", "vramMb": 512, "backendName": "ignored"})
    assert user.config_prefix == "new"
    assert user.vram_mb == 512
    assert user.backend_name == "stt.user"


def test_delete_backend_refused_when_cards_reference_it(db_session):
    """被卡片引用的行一律拒绝删除；无引用行删除成功；不存在的行返回 False。"""
    from app.models.mdl_registry import MdlCard

    _add_backend(db_session, "stt.used")
    _add_backend(db_session, "stt.free")
    db_session.add(MdlCard(model_id="card-1", kind="stt", backend_name="stt.used"))
    db_session.flush()

    with pytest.raises(ValueError, match="in_use"):
        repo.delete_backend(db_session, "stt.used")
    assert repo.delete_backend(db_session, "stt.free") is True
    assert repo.delete_backend(db_session, "stt.missing") is False


def test_upsert_backend_skips_user_row_without_touching_synced_at(db_session):
    """user 行被 agent 上报撞名：字段与 synced_at 原样保留，仅 warning。"""
    from datetime import UTC, datetime

    stamp = datetime.now(UTC)
    user = _add_backend(db_session, "llm.custom", source="user", kind="llm", config_prefix="custom", synced_at=stamp)

    repo.upsert_backend(db_session, {"backendKey": "llm.custom", "kind": "stt", "configPrefix": "agent", "vramMb": 99})

    assert user.kind == "llm"
    assert user.config_prefix == "custom"
    assert user.vram_mb is None
    assert user.synced_at == stamp


def test_upsert_backend_overwrites_seed_row(db_session):
    """回归保护：种子/Agent 行仍按既有语义被同步覆盖。"""
    seed = _add_backend(db_session, "stt.seed2", kind="stt", config_prefix="old")

    repo.upsert_backend(db_session, {"backendKey": "stt.seed2", "kind": "stt", "configPrefix": "new", "vramMb": 128})

    assert seed.config_prefix == "new"
    assert seed.vram_mb == 128
    assert seed.synced_at is not None
