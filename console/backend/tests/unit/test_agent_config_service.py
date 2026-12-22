"""Task 5（2026-11-17 原型对齐计划）——agent 目标配置渲染与版本内核。

复用 renderer_service.render_yaml + publish_flow_service.require_profile/entries，
不新写渲染器。profile 回落顺序：机器 profile → param_cluster.baseline_profile → prod。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.config import console as console_settings
from app.core.errors import ApiError
from app.db.base import Base
from app.models.bas_machine import BasMachine
from app.models.bas_cluster import BasCluster
from app.models.cfg_machine_config import CfgMachineDraft
from app.repositories.bas_machine_repository import BasMachineRepository
from app.services import agent_config_service, cfg_machine_config_service
from app.services.bas_machine_service import BasMachineCreate

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "parameter-catalog.min.yaml"

# 与 tests/integration/test_drafts.py 同构的最小 profile：vad-main 块带 min_silence_ms。
PROFILE_YAML = """\
schema_version: 1
runtime:
  log_level: info
blocks:
  vad-main: {kind: vad, backend: silero, settings: {min_silence_ms: 700}}
"""


@pytest.fixture
def db_session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}", future=True)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, future=True)
    session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def config_dir(tmp_path, seed_catalog, seed_profile):
    directory = tmp_path / "config"
    directory.mkdir()
    # staging 的内容刻意不同，供“profile 回落”用例区分渲染源。
    (directory / "prod.yaml").write_text(PROFILE_YAML, encoding="utf-8")
    (directory / "staging.yaml").write_text(
        PROFILE_YAML.replace("log_level: info", "log_level: debug"), encoding="utf-8"
    )
    # 运行时只认数据库：目录与配置档基底都要先灌库（盘上文件只是播种材料）。
    seed_catalog(FIXTURE)
    seed_profile("prod", directory / "prod.yaml")
    seed_profile("staging", directory / "staging.yaml")
    return directory


def _machine(db_session, machine_id: str = "node-a01", profile: str | None = None,
             cluster_id: str = "default") -> None:
    BasMachineRepository(db_session).create(
        row=BasMachine(machine_id=machine_id, cluster_id=cluster_id, profile=profile)
    )


def test_render_target_increments_version_but_keeps_stable_etag(config_dir, db_session):
    _machine(db_session)
    version_one, etag_one, *_ = agent_config_service.render_target(db_session, "node-a01")
    version_two, etag_two, text, _env_text = agent_config_service.render_target(db_session, "node-a01")

    assert (version_one, version_two) == (1, 2)
    assert etag_two == etag_one, "内容未变时 etag 必须稳定"
    assert "schema_version: 1" in text


def test_render_target_overlays_machine_draft(config_dir, db_session):
    _machine(db_session)
    db_session.add(CfgMachineDraft(machine_id="node-a01", param_key="vad.min_silence_ms", value="900"))
    db_session.commit()

    _version, _etag, text, _env_text = agent_config_service.render_target(db_session, "node-a01")
    assert "min_silence_ms: 900" in text


def test_draft_free_render_equals_live(config_dir, db_session):
    _machine(db_session)
    _version, _etag, text, _env_text = agent_config_service.render_target(db_session, "node-a01")
    assert "min_silence_ms: 700" in text
    assert "min_silence_ms: 900" not in text


def test_profile_falls_back_to_cluster_baseline(config_dir, db_session):
    db_session.add(BasCluster(name="gamma", baseline_profile="staging"))
    _machine(db_session, cluster_id="gamma")
    _version, _etag, text, _env_text = agent_config_service.render_target(db_session, "node-a01")
    assert "log_level: debug" in text, "回落到集群 baseline_profile=staging"


def test_peek_version_reads_the_latest_row(config_dir, db_session):
    _machine(db_session)
    assert agent_config_service.peek_version(db_session, "node-a01") == 0
    agent_config_service.render_target(db_session, "node-a01")
    agent_config_service.render_target(db_session, "node-a01")
    assert agent_config_service.peek_version(db_session, "node-a01") == 2


def test_secret_keys_are_filtered_out():
    values = {
        "db.password": "hunter2",
        "jwt_secret": "s3cr3t",
        "service_token": "t0k3n",
        "llm.api_key": "sk-x",
        "vad.min_silence_ms": "700",
        "llm.api-key": "sk-y",
    }
    filtered = agent_config_service.secret_keys_filtered(values)
    assert filtered == {"vad.min_silence_ms": "700"}


def test_render_target_for_unknown_machine_raises_key_error(config_dir, db_session):
    with pytest.raises(KeyError):
        agent_config_service.render_target(db_session, "ghost")


def test_preview_render_reports_refused_without_persisting(config_dir, db_session):
    """P0-b：预检返回 refused（含 backend）与 applied_keys，且不落版本快照。"""
    _machine(db_session)
    db_session.add(CfgMachineDraft(machine_id="node-a01", param_key="vad.min_silence_ms", value="900"))
    # 最小 profile 只有 vad 块；llm 键没有 llm block 落点 → refused。
    db_session.add(CfgMachineDraft(machine_id="node-a01", param_key="llm.model_name", value="qwen-x"))
    db_session.commit()

    before = agent_config_service.peek_version(db_session, "node-a01")
    preview = agent_config_service.preview_render(db_session, "node-a01")

    assert preview["valid"] is False
    refused = {item["key"]: item for item in preview["refused"]}
    assert "llm.model_name" in refused
    assert refused["llm.model_name"]["reason"]
    assert "backend" in refused["llm.model_name"]
    assert "vad.min_silence_ms" in preview["applied_keys"]
    assert preview["draft_key_count"] == 2
    # 预检不得落快照/递增版本
    assert agent_config_service.peek_version(db_session, "node-a01") == before

    # 严格渲染仍抛 400（既有语义不变）
    with pytest.raises(ApiError) as exc:
        agent_config_service.render_target(db_session, "node-a01")
    assert exc.value.status == 400
    assert any(item["key"] == "llm.model_name" for item in exc.value.detail)


def test_partial_render_skips_refused_and_persists_rest(config_dir, db_session):
    """P0-b：partial 渲染跳过 refused、正常落快照，pull 附带 refused/warnings。"""
    _machine(db_session)
    db_session.add(CfgMachineDraft(machine_id="node-a01", param_key="vad.min_silence_ms", value="900"))
    db_session.add(CfgMachineDraft(machine_id="node-a01", param_key="llm.model_name", value="qwen-x"))
    db_session.commit()

    data, status, etag = agent_config_service.pull(db_session, "node-a01", "", partial=True)
    assert status == 200
    assert data is not None and etag
    assert "min_silence_ms: 900" in data["yaml_text"]
    assert "qwen-x" not in data["yaml_text"]
    assert [item["key"] for item in data["refused"]] == ["llm.model_name"]
    assert data["warnings"] == [
        f"llm.model_name: {data['refused'][0]['reason']}"
    ]
    # partial 同样落版本快照，维持 etag/ack 闭环
    assert agent_config_service.peek_version(db_session, "node-a01") == 1

    # 相同 etag 再拉 → 304
    again, again_status, _ = agent_config_service.pull(
        db_session, "node-a01", etag, partial=True
    )
    assert again_status == 304 and again is None


def test_delete_draft_keys_removes_rows_with_optimistic_lock(config_dir, db_session):
    """P0-b：一键移除 refused 键的服务层：乐观锁 + 审计 + 预检转绿。"""
    _machine(db_session)
    db_session.add(CfgMachineDraft(machine_id="node-a01", param_key="vad.min_silence_ms", value="900"))
    db_session.add(CfgMachineDraft(machine_id="node-a01", param_key="llm.model_name", value="qwen-x"))
    db_session.commit()

    draft = cfg_machine_config_service.get_draft(db_session, "node-a01")
    assert draft["version"] == 2

    with pytest.raises(ApiError) as stale:
        cfg_machine_config_service.delete_draft_keys(
            db_session, "node-a01", ["llm.model_name"], base_version=99, actor="alice"
        )
    assert stale.value.status == 409

    with pytest.raises(ApiError) as empty:
        cfg_machine_config_service.delete_draft_keys(
            db_session, "node-a01", [], base_version=2, actor="alice"
        )
    assert empty.value.status == 400

    result = cfg_machine_config_service.delete_draft_keys(
        db_session, "node-a01", ["llm.model_name"], base_version=2, actor="alice"
    )
    assert result["removed"] == ["llm.model_name"]
    assert result["version"] == 1
    assert set(result["values"]) == {"vad.min_silence_ms"}

    preview = agent_config_service.preview_render(db_session, "node-a01")
    assert preview["valid"] is True
    assert preview["refused"] == []
