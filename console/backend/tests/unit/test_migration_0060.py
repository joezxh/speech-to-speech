"""0060 契约对齐迁移：数据清洗/回填/去重 + sqlite 表重建 + downgrade。

离线 SQL 产物的全链路执行由 test_schema_sql.py 覆盖；本文件在临时 sqlite
文件上真实 upgrade 到 0059、灌入旧形态数据，再 upgrade head 校验数据迁移，
最后 downgrade 回 0059 验证回滚路径可执行。
"""

from __future__ import annotations

import json
import pathlib

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from app.config import database

BACKEND_ROOT = pathlib.Path(__file__).resolve().parents[2]
PREV_REVISION = "0059_ops_kv_probe_event"
HEAD_REVISION = "0060_service_registry_contract_alignment"


def _config() -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    return cfg


def _upgrade(monkeypatch, url: str, revision: str) -> None:
    monkeypatch.setattr(database, "database_url", url)
    command.upgrade(_config(), revision)


def _downgrade(monkeypatch, url: str, revision: str) -> None:
    monkeypatch.setattr(database, "database_url", url)
    command.downgrade(_config(), revision)


def _columns(conn, table: str) -> dict:
    return {row[1]: row for row in conn.exec_driver_sql(f"PRAGMA table_info({table})")}


def _index_names(conn, table: str) -> set[str]:
    return {row[1] for row in conn.exec_driver_sql(f"PRAGMA index_list({table})")}


# 旧形态 fixture（0059 结构：mdl_service 带 model_card_id、machine_id 默认 ''；
# mdl_deployment.model_card_id NOT NULL 且三元组唯一）。全部走 driver 原生 SQL，
# 避免 SQLAlchemy text() 把 JSON/时间字面量里的冒号识别成绑定参数。
LEGACY_FIXTURE_SQL = [
    """
    INSERT INTO mdl_card
        (model_id, name, default_load_params, service_tags, created_at, updated_at)
    VALUES
        ('demo-asr', 'Demo ASR', '{}', '[]',
         '2025-01-01 00:00:00', '2025-01-01 00:00:00')
    """,
    """
    INSERT INTO mdl_service (
        id, service_id, machine_id, kind, engine, port, endpoint, state,
        reg_info, model_card_id, created_at, updated_at
    ) VALUES (
        1, 'svc-empty', '', 'pipeline', '', NULL, '', 'registered',
        '{"probeKey":"p","vramGb":8,"group":"g1"}', NULL,
        '2025-01-01 00:00:00', '2025-01-01 00:00:00'
    )
    """,
    """
    INSERT INTO mdl_service (
        id, service_id, machine_id, kind, engine, port, endpoint, state,
        reg_info, model_card_id, created_at, updated_at
    ) VALUES (
        2, 'svc-card', 'm1', 'stt', 'whisper', 7000,
        'http://127.0.0.1:7000', 'registered', '{}', 'demo-asr',
        '2025-01-01 00:00:00', '2025-01-01 00:00:00'
    )
    """,
    """
    INSERT INTO mdl_service (
        id, service_id, machine_id, kind, engine, port, endpoint, state,
        reg_info, model_card_id, created_at, updated_at
    ) VALUES (
        3, 'web', 'm1', 'llm', '', 8000, '', 'registered', '{}', NULL,
        '2025-01-01 00:00:00', '2025-01-01 00:00:00'
    )
    """,
    """
    INSERT INTO mdl_deployment (
        id, machine_id, model_card_id, service_id, startup_params,
        collected_at, agent_state, verified_at
    ) VALUES (
        10, 'm1', 'demo-asr', 'svc-card', '{"device":"cuda"}',
        '2025-01-03 00:00:00', 'online', NULL
    )
    """,
    # 同 (m1, web) 两行：旧未知卡片 + 新已知卡片，验证孤儿降级与去重合并。
    """
    INSERT INTO mdl_deployment (
        id, machine_id, model_card_id, service_id, startup_params,
        collected_at, agent_state, verified_at
    ) VALUES (
        11, 'm1', 'unknown-model', 'web', '{"gpu":0}',
        '2025-01-01 00:00:00', 'online', NULL
    )
    """,
    """
    INSERT INTO mdl_deployment (
        id, machine_id, model_card_id, service_id, startup_params,
        collected_at, agent_state, verified_at
    ) VALUES (
        12, 'm1', 'demo-asr', 'web', '{"gpu":1}',
        '2025-02-01 00:00:00', 'online', NULL
    )
    """,
]


def test_upgrade_cleans_backfills_dedups_and_rebuilds(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'm0060.db').as_posix()}"
    _upgrade(monkeypatch, url, PREV_REVISION)

    engine = sa.create_engine(url)
    with engine.begin() as conn:
        for statement in LEGACY_FIXTURE_SQL:
            conn.exec_driver_sql(statement)

    _upgrade(monkeypatch, url, HEAD_REVISION)

    with engine.connect() as conn:
        svc_cols = _columns(conn, "mdl_service")
        dep_cols = _columns(conn, "mdl_deployment")

        # ---- 结构：列增删与可空性 ----
        assert "model_card_id" not in svc_cols
        assert {"service_key", "source"} <= set(svc_cols)
        assert svc_cols["machine_id"][3] == 0  # notnull=0
        assert {"model_name", "created_at", "updated_at"} <= set(dep_cols)
        assert dep_cols["model_card_id"][3] == 0
        assert dep_cols["model_name"][3] == 1

        # ---- 索引 ----
        assert {
            "ix_mdl_service_machine_id",
            "ix_mdl_service_kind",
            "ix_mdl_service_state",
            "ix_mdl_service_machine_service_key",
        } <= _index_names(conn, "mdl_service")
        assert {
            "ix_mdl_deployment_machine_id",
            "ix_mdl_deployment_service_id",
            "ix_mdl_deployment_model_card_id",
        } <= _index_names(conn, "mdl_deployment")

        # ---- 服务清洗/回填 ----
        empty_row = conn.execute(
            sa.text(
                "SELECT machine_id, service_key, source, reg_info "
                "FROM mdl_service WHERE id = 1"
            )
        ).one()
        assert empty_row[0] is None  # '' -> NULL
        assert empty_row[1] == "svc-empty"  # service_key 回填
        assert empty_row[2] == "manual"
        reg_info = json.loads(empty_row[3])
        assert "probeKey" not in reg_info
        assert "vramGb" not in reg_info
        assert reg_info["group"] == "g1"

        # ---- service.model_card_id 已收敛到 deployment ----
        card_dep = conn.execute(
            sa.text(
                "SELECT model_card_id, model_name, startup_params "
                "FROM mdl_deployment WHERE machine_id='m1' AND service_id='svc-card'"
            )
        ).one()
        assert card_dep[0] == "demo-asr"
        assert card_dep[1] == "demo-asr"
        assert json.loads(card_dep[2]) == {"device": "cuda"}

        # ---- 重复 (machine, service) 去重：保留最新 id=12 ----
        web_rows = conn.execute(
            sa.text(
                "SELECT id, model_card_id, model_name, startup_params "
                "FROM mdl_deployment WHERE machine_id='m1' AND service_id='web' "
                "ORDER BY id"
            )
        ).all()
        assert len(web_rows) == 1
        keeper = web_rows[0]
        assert keeper[0] == 12
        assert keeper[1] == "demo-asr"
        params = json.loads(keeper[3])
        merged = params["mergedSnapshots"]
        assert len(merged) == 1
        assert merged[0]["mergedFromDeploymentId"] == 11
        assert merged[0]["modelName"] == "unknown-model"
        # 孤儿卡片在去重前已被降级：id=11 原 card 不存在于 mdl_card。
        assert merged[0]["modelCardId"] is None

        # ---- 新唯一约束：同 (machine_id, service_id) 不能再插第二行 ----
        with pytest.raises(sa.exc.IntegrityError):
            with engine.begin() as write_conn:
                write_conn.exec_driver_sql(
                    "INSERT INTO mdl_deployment "
                    "(machine_id, model_card_id, model_name, service_id, "
                    "startup_params, created_at, updated_at) "
                    "VALUES ('m1', NULL, 'x', 'web', '{}', "
                    "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                )

    # ---- downgrade 回 0059：旧列恢复、数据仍在 ----
    _downgrade(monkeypatch, url, PREV_REVISION)
    with engine.connect() as conn:
        svc_cols = _columns(conn, "mdl_service")
        dep_cols = _columns(conn, "mdl_deployment")
        assert "model_card_id" in svc_cols
        assert "service_key" not in svc_cols
        assert "source" not in svc_cols
        assert "model_name" not in dep_cols
        assert "created_at" not in dep_cols
        assert "updated_at" not in dep_cols

        count = conn.execute(sa.text("SELECT COUNT(*) FROM mdl_service")).scalar()
        assert count == 3
        # svc-card 的卡片关联从 deployment 回填到旧列。
        backfilled = conn.execute(
            sa.text("SELECT model_card_id FROM mdl_service WHERE id = 2")
        ).scalar()
        assert backfilled == "demo-asr"

    engine.dispose()


def test_upgrade_blocks_empty_machine_with_card(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'm0060_block.db').as_posix()}"
    _upgrade(monkeypatch, url, PREV_REVISION)
    engine = sa.create_engine(url)
    with engine.begin() as conn:
        conn.exec_driver_sql(
            """
            INSERT INTO mdl_service (
                id, service_id, machine_id, kind, engine, port, endpoint, state,
                reg_info, model_card_id, created_at, updated_at
            ) VALUES (
                1, 'orphan-card-service', '', 'pipeline', '', NULL, '',
                'registered', '{}', 'demo-asr',
                '2025-01-01 00:00:00', '2025-01-01 00:00:00'
            )
            """
        )

    with pytest.raises(Exception):
        _upgrade(monkeypatch, url, HEAD_REVISION)
    engine.dispose()
