"""service-registry 契约对齐：service_key/source、deployment 唯一事实来源。

Revision ID: 0060_registry_alignment
Revises: 0059_ops_kv_probe_event

变更要点：

- ``mdl_service`` 增加 ``service_key`` / ``source``，``machine_id`` 可空，
  删除 ``model_card_id``（模型关系统一由 ``mdl_deployment`` 承载）；
  增加 port/state CHECK 与 machine_id/kind/state/(machine_id,service_key) 索引。
- ``mdl_deployment`` 的 ``model_card_id`` 改为可空且 FK ON DELETE SET NULL，
  增加 ``model_name`` / ``created_at`` / ``updated_at``，唯一约束由
  ``(machine_id, model_card_id, service_id)`` 换为 ``(machine_id, service_id)``。
- 数据清洗：空串 machine_id 置 NULL；丢弃 reg_info 的 probeKey/vramGb；
  service_key 回填 service_id；同 (machine_id, service_id) 的重复 deployment
  合并为最新一行，被合并快照写入 ``startup_params.mergedSnapshots``；
  孤儿/未知 model_card_id 降级为 model_name 文本。

设计约束：在线 PG/sqlite 均经 inspector 做存在性守卫，可重复执行；离线
``--sql`` 模式面向全新迁移链，直接渲染顺序 DDL。sqlite 不支持 ALTER 加
CHECK/改 FK，采用“建新表 → 拷贝转换 → DROP → RENAME”的表重建。
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import context, op

revision = "0060_registry_alignment"
down_revision = "0059_ops_kv_probe_event"
branch_labels = None
depends_on = None

SERVICE = "mdl_service"
DEPLOYMENT = "mdl_deployment"

DEPRECATED_REG_INFO_KEYS = ("probeKey", "vramGb")

# 与 app/models/mdl_service.py 的索引/约束名保持一致。
SERVICE_INDEXES = (
    "ix_mdl_service_machine_id",
    "ix_mdl_service_kind",
    "ix_mdl_service_state",
    "ix_mdl_service_machine_service_key",
)
DEPLOYMENT_INDEXES = (
    "ix_mdl_deployment_machine_id",
    "ix_mdl_deployment_service_id",
    "ix_mdl_deployment_model_card_id",
)


# --------------------------------------------------------------------------- #
# 环境助手
# --------------------------------------------------------------------------- #


def _is_pg() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def _offline() -> bool:
    return context.is_offline_mode()


def _table_names() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _columns(table: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    if table not in inspector.get_table_names():
        return set()
    return {column["name"] for column in inspector.get_columns(table)}


def _has_column(table: str, column: str) -> bool:
    return column in _columns(table)


def _has_index(table: str, name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if table not in inspector.get_table_names():
        return False
    return any(index["name"] == name for index in inspector.get_indexes(table))


# --------------------------------------------------------------------------- #
# PG 幂等 DDL 助手（DO 块；在线/离线渲染同一文本）
# --------------------------------------------------------------------------- #


def _pg_constraint_exists(table: str, name: str) -> str:
    return (
        "EXISTS (SELECT 1 FROM pg_constraint "
        f"WHERE conrelid = '{table}'::regclass AND conname = '{name}')"
    )


def _pg_do(condition: str, ddl: str) -> None:
    op.execute(sa.text(f"DO $$ BEGIN IF {condition} THEN {ddl}; END IF; END $$;"))


def _pg_drop_constraint(table: str, name: str) -> None:
    _pg_do(_pg_constraint_exists(table, name), f"ALTER TABLE {table} DROP CONSTRAINT {name}")


def _pg_add_constraint_if_missing(table: str, name: str, ddl_fragment: str) -> None:
    _pg_do(
        f"NOT {_pg_constraint_exists(table, name)}",
        f"ALTER TABLE {table} ADD CONSTRAINT {name} {ddl_fragment}",
    )


def _pg_rename_constraint(table: str, old: str, new: str) -> None:
    condition = (
        f"{_pg_constraint_exists(table, old)} "
        f"AND NOT {_pg_constraint_exists(table, new)}"
    )
    _pg_do(condition, f"ALTER TABLE {table} RENAME CONSTRAINT {old} TO {new}")


def _pg_rename_sequence(old: str, new: str) -> None:
    condition = (
        f"EXISTS (SELECT 1 FROM pg_class WHERE relkind = 'S' AND relname = '{old}') "
        f"AND NOT EXISTS (SELECT 1 FROM pg_class WHERE relkind = 'S' AND relname = '{new}')"
    )
    _pg_do(condition, f"ALTER SEQUENCE {old} RENAME TO {new}")


# --------------------------------------------------------------------------- #
# 列新增（在线 inspector 守卫；离线无条件渲染）
# --------------------------------------------------------------------------- #


def _add_columns() -> None:
    new_columns = (
        (
            SERVICE,
            sa.Column("service_key", sa.String(length=128), nullable=False, server_default=""),
        ),
        (
            SERVICE,
            sa.Column("source", sa.String(length=16), nullable=False, server_default="manual"),
        ),
        (
            DEPLOYMENT,
            sa.Column("model_name", sa.String(length=512), nullable=False, server_default=""),
        ),
        (
            DEPLOYMENT,
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
        ),
        (
            DEPLOYMENT,
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
        ),
    )
    for table, column in new_columns:
        if _offline() or not _has_column(table, column.name):
            op.add_column(table, column)


# --------------------------------------------------------------------------- #
# 在线数据清洗 / 回填 / 去重（离线脚本面向全新库，无数据可洗）
# --------------------------------------------------------------------------- #


def _data_alignment() -> None:
    bind = op.get_bind()
    service_columns = _columns(SERVICE)

    service_table = sa.table(
        SERVICE,
        sa.column("id", sa.Integer),
        sa.column("service_id", sa.String),
        sa.column("machine_id", sa.String),
        sa.column("service_key", sa.String),
        sa.column("source", sa.String),
        sa.column("reg_info", sa.JSON),
        *(
            [sa.column("model_card_id", sa.String)]
            if "model_card_id" in service_columns
            else []
        ),
    )
    deployment_table = sa.table(
        DEPLOYMENT,
        sa.column("id", sa.Integer),
        sa.column("machine_id", sa.String),
        sa.column("service_id", sa.String),
        sa.column("model_card_id", sa.String),
        sa.column("model_name", sa.String),
        sa.column("startup_params", sa.JSON),
        sa.column("agent_state", sa.String),
        sa.column("collected_at", sa.DateTime),
    )

    # 1) 契约守卫：空 machine_id + 非空 model_card_id 无法迁移为 deployment
    #    （deployment.machine_id 仍 NOT NULL），必须人工先补机器归属。
    if "model_card_id" in service_columns:
        blocker = bind.execute(
            sa.text(
                f"SELECT service_id FROM {SERVICE} "
                "WHERE COALESCE(machine_id, '') = '' AND model_card_id IS NOT NULL "
                "LIMIT 1"
            )
        ).first()
        if blocker is not None:
            raise RuntimeError(
                "0060 迁移中止：mdl_service 行 "
                f"service_id={blocker[0]!r} 的 machine_id 为空但 model_card_id 非空，"
                "无法在 NOT NULL 的 mdl_deployment 上重建模型关联；"
                "请先为该服务补 machine_id（或清空 model_card_id）后重跑迁移。"
            )

    # 2) 清洗 reg_info 的废弃键（probeKey/vramGb）。
    for row_id, reg_info in bind.execute(
        sa.select(service_table.c.id, service_table.c.reg_info)
    ).all():
        if isinstance(reg_info, dict) and any(
            key in reg_info for key in DEPRECATED_REG_INFO_KEYS
        ):
            cleaned = {
                key: value
                for key, value in reg_info.items()
                if key not in DEPRECATED_REG_INFO_KEYS
            }
            bind.execute(
                sa.update(service_table)
                .where(service_table.c.id == row_id)
                .values(reg_info=cleaned)
            )

    # 3) service_key 回填为 service_id；source 空值校正为 manual。
    bind.execute(
        sa.update(service_table)
        .where(
            sa.or_(
                service_table.c.service_key == "",
                service_table.c.service_key.is_(None),
            )
        )
        .values(service_key=service_table.c.service_id)
    )
    bind.execute(
        sa.text(
            f"UPDATE {SERVICE} SET source = 'manual' "
            "WHERE source IS NULL OR source = ''"
        )
    )

    # 4) deployment.model_name 从旧 model_card_id 回填。
    bind.execute(
        sa.update(deployment_table)
        .where(
            sa.and_(
                deployment_table.c.model_name == "",
                deployment_table.c.model_card_id.is_not(None),
            )
        )
        .values(model_name=deployment_table.c.model_card_id)
    )

    # 5) 孤儿 model_card_id（mdl_card 中不存在）降级为 model_name 文本。
    card_table = sa.table("mdl_card", sa.column("model_id", sa.String))
    known_cards = {row[0] for row in bind.execute(sa.select(card_table.c.model_id)).all()}
    for dep_id, card_id, model_name in bind.execute(
        sa.select(
            deployment_table.c.id,
            deployment_table.c.model_card_id,
            deployment_table.c.model_name,
        )
    ).all():
        if card_id and card_id not in known_cards:
            bind.execute(
                sa.update(deployment_table)
                .where(deployment_table.c.id == dep_id)
                .values(
                    model_card_id=None,
                    model_name=(model_name or card_id)[:512],
                )
            )

    # 6) 旧 mdl_service.model_card_id 收敛到 (machine_id, service_id) deployment。
    if "model_card_id" in service_columns:
        service_rows = bind.execute(
            sa.select(
                service_table.c.service_id,
                service_table.c.machine_id,
                service_table.c.model_card_id,
            )
        ).all()
        for service_id, machine_id, card_id in service_rows:
            if not card_id or not machine_id:
                continue
            existing = bind.execute(
                sa.select(deployment_table).where(
                    deployment_table.c.machine_id == machine_id,
                    deployment_table.c.service_id == service_id,
                )
            ).first()
            if existing is None:
                bind.execute(
                    sa.insert(deployment_table).values(
                        machine_id=machine_id,
                        service_id=service_id,
                        model_card_id=card_id,
                        model_name=card_id[:512],
                        startup_params={},
                        agent_state="unregistered",
                    )
                )
            elif not existing.model_card_id:
                bind.execute(
                    sa.update(deployment_table)
                    .where(deployment_table.c.id == existing.id)
                    .values(
                        model_card_id=card_id,
                        model_name=existing.model_name or card_id[:512],
                    )
                )

    # 7) 去重合并同 (machine_id, service_id) 的多行 deployment，保留最新行。
    all_deployments = bind.execute(
        sa.select(deployment_table).order_by(deployment_table.c.id)
    ).all()
    groups: dict[tuple, list] = {}
    for row in all_deployments:
        groups.setdefault((row.machine_id, row.service_id), []).append(row)

    for (machine_id, service_id), group in groups.items():
        if len(group) == 1:
            continue

        def rank(row):
            # collected_at 可能为 None：先用布尔位分层，避免 datetime/None 比较。
            return (row.collected_at is not None, row.collected_at, row.id)

        keeper = max(group, key=rank)
        losers = [row for row in group if row.id != keeper.id]

        params = keeper.startup_params if isinstance(keeper.startup_params, dict) else {}
        snapshots = list(params.get("mergedSnapshots") or [])
        for loser in losers:
            snapshots.append(
                {
                    "mergedFromDeploymentId": loser.id,
                    "modelCardId": loser.model_card_id,
                    "modelName": loser.model_name or "",
                    "agentState": loser.agent_state or "",
                    "collectedAt": (
                        loser.collected_at.isoformat() if loser.collected_at else None
                    ),
                    "startupParams": (
                        loser.startup_params
                        if isinstance(loser.startup_params, dict)
                        else {}
                    ),
                }
            )
        merged_params = {**params, "mergedSnapshots": snapshots}

        card_id = keeper.model_card_id
        model_name = keeper.model_name or ""
        newest_losers = sorted(losers, key=rank, reverse=True)
        if not card_id:
            for loser in newest_losers:
                if loser.model_card_id:
                    card_id = loser.model_card_id
                    break
        if not model_name:
            for loser in newest_losers:
                if loser.model_name:
                    model_name = loser.model_name
                    break
            if not model_name and card_id:
                model_name = card_id

        bind.execute(
            sa.update(deployment_table)
            .where(deployment_table.c.id == keeper.id)
            .values(
                startup_params=merged_params,
                model_card_id=card_id,
                model_name=model_name[:512],
            )
        )
        for loser in losers:
            bind.execute(
                sa.delete(deployment_table).where(deployment_table.c.id == loser.id)
            )


# --------------------------------------------------------------------------- #
# PG 结构改造
# --------------------------------------------------------------------------- #


def _upgrade_pg() -> None:
    # mdl_service.machine_id 改可空（先放开再清洗空串）。
    op.execute(sa.text(f"ALTER TABLE {SERVICE} ALTER COLUMN machine_id DROP NOT NULL"))
    op.execute(sa.text(f"ALTER TABLE {SERVICE} ALTER COLUMN machine_id DROP DEFAULT"))
    op.execute(sa.text(f"UPDATE {SERVICE} SET machine_id = NULL WHERE machine_id = ''"))

    # 0030 重命名遗留：旧表名 service_registry/model_deployment 的 PK 与 sequence。
    _pg_rename_constraint(SERVICE, "service_registry_pkey", f"pk_{SERVICE}")
    _pg_rename_constraint(SERVICE, "pk_service_registry", f"pk_{SERVICE}")
    _pg_rename_sequence("service_registry_id_seq", f"{SERVICE}_id_seq")
    _pg_rename_constraint(DEPLOYMENT, "model_deployment_pkey", f"pk_{DEPLOYMENT}")
    _pg_rename_constraint(DEPLOYMENT, "pk_model_deployment", f"pk_{DEPLOYMENT}")
    _pg_rename_sequence("model_deployment_id_seq", f"{DEPLOYMENT}_id_seq")

    # 删除 mdl_service.model_card_id（先删其 FK）。
    _pg_drop_constraint(SERVICE, "fk_mdl_service_model_card_id_mdl_card")
    op.execute(sa.text(f"ALTER TABLE {SERVICE} DROP COLUMN IF EXISTS model_card_id"))

    # mdl_deployment.model_card_id 可空，FK 换 ON DELETE SET NULL。
    _pg_drop_constraint(DEPLOYMENT, "fk_mdl_deployment_model_card_id_mdl_card")
    op.execute(
        sa.text(f"ALTER TABLE {DEPLOYMENT} ALTER COLUMN model_card_id DROP NOT NULL")
    )
    _pg_add_constraint_if_missing(
        DEPLOYMENT,
        "fk_mdl_deployment_model_card_id_mdl_card",
        "FOREIGN KEY (model_card_id) REFERENCES mdl_card (model_id) ON DELETE SET NULL",
    )

    # 唯一约束：三列旧三元组 -> (machine_id, service_id)。
    _pg_drop_constraint(DEPLOYMENT, "uq_model_deployment_triple")
    op.execute(sa.text("DROP INDEX IF EXISTS uq_model_deployment_triple"))
    _pg_add_constraint_if_missing(
        DEPLOYMENT,
        "uq_mdl_deployment_machine_service",
        "UNIQUE (machine_id, service_id)",
    )

    # CHECK 约束。
    _pg_add_constraint_if_missing(
        SERVICE,
        "ck_mdl_service_port_range",
        "CHECK (port IS NULL OR (port >= 1 AND port <= 65535))",
    )
    _pg_add_constraint_if_missing(
        SERVICE,
        "ck_mdl_service_state",
        "CHECK (state IN ('registered', 'draining'))",
    )


# --------------------------------------------------------------------------- #
# sqlite 表重建（ADD CONSTRAINT/ALTER FK 不支持，一律建新表拷贝）
# --------------------------------------------------------------------------- #


def _sqlite_service_statements(columns: set[str]) -> list[str]:
    select_items = ["id", "service_id"]
    select_items.append("service_key" if "service_key" in columns else "service_id AS service_key")
    select_items.append("source" if "source" in columns else "'manual' AS source")
    select_items.append(
        "NULLIF(machine_id, '') AS machine_id"
        if "machine_id" in columns
        else "NULL AS machine_id"
    )
    for name, fallback in (
        ("kind", "'pipeline'"),
        ("engine", "''"),
        ("port", "NULL"),
        ("endpoint", "''"),
        ("state", "'registered'"),
        ("reg_info", "'{}'"),
    ):
        select_items.append(name if name in columns else f"{fallback} AS {name}")
    for name in ("created_at", "updated_at"):
        select_items.append(
            name if name in columns else f"CURRENT_TIMESTAMP AS {name}"
        )

    create_table = f"""
CREATE TABLE {SERVICE}_new (
    id INTEGER NOT NULL PRIMARY KEY,
    service_id VARCHAR(128) NOT NULL,
    service_key VARCHAR(128) NOT NULL DEFAULT '',
    source VARCHAR(16) NOT NULL DEFAULT 'manual',
    machine_id VARCHAR(64) REFERENCES bas_machine (machine_id) ON DELETE SET NULL,
    kind VARCHAR(32) NOT NULL DEFAULT 'pipeline',
    engine VARCHAR(64) NOT NULL DEFAULT '',
    port INTEGER,
    endpoint VARCHAR(255) NOT NULL DEFAULT '',
    state VARCHAR(16) NOT NULL DEFAULT 'registered',
    reg_info JSON NOT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    CONSTRAINT uq_service_registry_id UNIQUE (service_id),
    CONSTRAINT ck_mdl_service_port_range CHECK (port IS NULL OR (port >= 1 AND port <= 65535)),
    CONSTRAINT ck_mdl_service_state CHECK (state IN ('registered', 'draining'))
)
""".strip()
    column_list = (
        "id, service_id, service_key, source, machine_id, kind, engine, port, "
        "endpoint, state, reg_info, created_at, updated_at"
    )
    return [
        create_table,
        (
            f"INSERT INTO {SERVICE}_new ({column_list}) "
            f"SELECT {', '.join(select_items)} FROM {SERVICE}"
        ),
        f"DROP TABLE {SERVICE}",
        f"ALTER TABLE {SERVICE}_new RENAME TO {SERVICE}",
    ]


def _sqlite_deployment_statements(columns: set[str]) -> list[str]:
    select_items = ["id", "machine_id", "service_id"]
    select_items.append(
        "model_card_id" if "model_card_id" in columns else "NULL AS model_card_id"
    )
    if "model_name" in columns:
        select_items.append("model_name")
    elif "model_card_id" in columns:
        select_items.append("COALESCE(model_card_id, '') AS model_name")
    else:
        select_items.append("'' AS model_name")
    select_items.append("startup_params")
    for name, fallback in (
        ("collected_at", "NULL"),
        ("agent_state", "'unregistered'"),
        ("verified_at", "NULL"),
    ):
        select_items.append(name if name in columns else f"{fallback} AS {name}")
    select_items.append(
        "created_at"
        if "created_at" in columns
        else (
            "COALESCE(collected_at, CURRENT_TIMESTAMP) AS created_at"
            if "collected_at" in columns
            else "CURRENT_TIMESTAMP AS created_at"
        )
    )
    select_items.append(
        "updated_at"
        if "updated_at" in columns
        else (
            "COALESCE(collected_at, CURRENT_TIMESTAMP) AS updated_at"
            if "collected_at" in columns
            else "CURRENT_TIMESTAMP AS updated_at"
        )
    )

    create_table = f"""
CREATE TABLE {DEPLOYMENT}_new (
    id INTEGER NOT NULL PRIMARY KEY,
    machine_id VARCHAR(64) NOT NULL REFERENCES bas_machine (machine_id) ON DELETE CASCADE,
    model_card_id VARCHAR(128) REFERENCES mdl_card (model_id) ON DELETE SET NULL,
    model_name VARCHAR(512) NOT NULL DEFAULT '',
    service_id VARCHAR(128) NOT NULL REFERENCES {SERVICE} (service_id) ON DELETE CASCADE,
    startup_params JSON NOT NULL,
    collected_at DATETIME,
    agent_state VARCHAR(16) NOT NULL DEFAULT 'unregistered',
    verified_at DATETIME,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_mdl_deployment_machine_service UNIQUE (machine_id, service_id)
)
""".strip()
    column_list = (
        "id, machine_id, model_card_id, model_name, service_id, startup_params, "
        "collected_at, agent_state, verified_at, created_at, updated_at"
    )
    return [
        create_table,
        (
            f"INSERT INTO {DEPLOYMENT}_new ({column_list}) "
            f"SELECT {', '.join(select_items)} FROM {DEPLOYMENT}"
        ),
        f"DROP TABLE {DEPLOYMENT}",
        f"ALTER TABLE {DEPLOYMENT}_new RENAME TO {DEPLOYMENT}",
    ]


def _upgrade_sqlite() -> None:
    if _offline():
        # 离线迁移链走到 0060 时的 0059 终态列集合（含本迁移刚渲染的 ADD COLUMN）。
        service_columns = {
            "id", "service_id", "service_key", "source", "machine_id", "kind",
            "engine", "port", "endpoint", "state", "reg_info", "model_card_id",
            "created_at", "updated_at",
        }
        deployment_columns = {
            "id", "machine_id", "model_card_id", "model_name", "service_id",
            "startup_params", "collected_at", "agent_state", "verified_at",
            "created_at", "updated_at",
        }
    else:
        service_columns = _columns(SERVICE)
        deployment_columns = _columns(DEPLOYMENT)

    # deployment 重建引用新 mdl_service，先重建 service。
    for statement in _sqlite_service_statements(service_columns):
        op.execute(sa.text(statement))
    for statement in _sqlite_deployment_statements(deployment_columns):
        op.execute(sa.text(statement))


# --------------------------------------------------------------------------- #
# 索引（两方言均支持 IF NOT EXISTS）
# --------------------------------------------------------------------------- #


def _create_indexes() -> None:
    statements = [
        f"CREATE INDEX IF NOT EXISTS {name} ON {SERVICE} ({columns})"
        for name, columns in (
            ("ix_mdl_service_machine_id", "machine_id"),
            ("ix_mdl_service_kind", "kind"),
            ("ix_mdl_service_state", "state"),
            ("ix_mdl_service_machine_service_key", "machine_id, service_key"),
        )
    ] + [
        f"CREATE INDEX IF NOT EXISTS {name} ON {DEPLOYMENT} ({columns})"
        for name, columns in (
            ("ix_mdl_deployment_machine_id", "machine_id"),
            ("ix_mdl_deployment_service_id", "service_id"),
            ("ix_mdl_deployment_model_card_id", "model_card_id"),
        )
    ]
    for statement in statements:
        op.execute(sa.text(statement))


# --------------------------------------------------------------------------- #
# upgrade / downgrade
# --------------------------------------------------------------------------- #


def upgrade() -> None:
    _add_columns()
    if not _offline():
        _data_alignment()
    if _is_pg():
        _upgrade_pg()
    else:
        _upgrade_sqlite()
    _create_indexes()


def downgrade() -> None:
    if _is_pg():
        _downgrade_pg()
    else:
        _downgrade_sqlite()


def _downgrade_pg() -> None:
    for name in (*SERVICE_INDEXES, *DEPLOYMENT_INDEXES):
        op.execute(sa.text(f"DROP INDEX IF EXISTS {name}"))

    _pg_drop_constraint(SERVICE, "ck_mdl_service_port_range")
    _pg_drop_constraint(SERVICE, "ck_mdl_service_state")
    _pg_drop_constraint(DEPLOYMENT, "uq_mdl_deployment_machine_service")

    # 恢复 mdl_service.model_card_id 并从最新 deployment 回填。
    op.execute(
        sa.text(
            f"ALTER TABLE {SERVICE} ADD COLUMN IF NOT EXISTS model_card_id VARCHAR(128)"
        )
    )
    _pg_add_constraint_if_missing(
        SERVICE,
        "fk_mdl_service_model_card_id_mdl_card",
        "FOREIGN KEY (model_card_id) REFERENCES mdl_card (model_id) ON DELETE SET NULL",
    )
    op.execute(
        sa.text(
            f"""
UPDATE {SERVICE} AS s
SET model_card_id = d.model_card_id
FROM (
    SELECT DISTINCT ON (machine_id, service_id) machine_id, service_id, model_card_id
    FROM {DEPLOYMENT}
    WHERE model_card_id IS NOT NULL
    ORDER BY machine_id, service_id, id DESC
) AS d
WHERE s.machine_id = d.machine_id AND s.service_id = d.service_id
""".strip()
        )
    )

    # machine_id 恢复 NOT NULL（NULL 先回落为空串，与 0059 旧契约一致）。
    op.execute(sa.text(f"UPDATE {SERVICE} SET machine_id = '' WHERE machine_id IS NULL"))
    op.execute(sa.text(f"ALTER TABLE {SERVICE} ALTER COLUMN machine_id SET NOT NULL"))
    op.execute(sa.text(f"ALTER TABLE {SERVICE} ALTER COLUMN machine_id SET DEFAULT ''"))

    # deployment 恢复旧 FK / NOT NULL / 三元组唯一约束，删除新列。
    _pg_drop_constraint(DEPLOYMENT, "fk_mdl_deployment_model_card_id_mdl_card")
    _pg_add_constraint_if_missing(
        DEPLOYMENT,
        "fk_mdl_deployment_model_card_id_mdl_card",
        "FOREIGN KEY (model_card_id) REFERENCES mdl_card (model_id) ON DELETE CASCADE",
    )
    op.execute(
        sa.text(
            f"UPDATE {DEPLOYMENT} SET model_card_id = '' WHERE model_card_id IS NULL"
        )
    )
    op.execute(
        sa.text(f"ALTER TABLE {DEPLOYMENT} ALTER COLUMN model_card_id SET NOT NULL")
    )
    op.execute(sa.text(f"ALTER TABLE {DEPLOYMENT} DROP COLUMN IF EXISTS model_name"))
    op.execute(sa.text(f"ALTER TABLE {DEPLOYMENT} DROP COLUMN IF EXISTS created_at"))
    op.execute(sa.text(f"ALTER TABLE {DEPLOYMENT} DROP COLUMN IF EXISTS updated_at"))
    _pg_add_constraint_if_missing(
        DEPLOYMENT,
        "uq_model_deployment_triple",
        "UNIQUE (machine_id, model_card_id, service_id)",
    )

    op.execute(sa.text(f"ALTER TABLE {SERVICE} DROP COLUMN IF EXISTS service_key"))
    op.execute(sa.text(f"ALTER TABLE {SERVICE} DROP COLUMN IF EXISTS source"))


def _downgrade_sqlite() -> None:
    for name in (*SERVICE_INDEXES, *DEPLOYMENT_INDEXES):
        op.execute(sa.text(f"DROP INDEX IF EXISTS {name}"))

    # 先重建 service（其 model_card_id 从最新 deployment 子查询回填）。
    service_old = f"""
CREATE TABLE {SERVICE}_old (
    id INTEGER NOT NULL PRIMARY KEY,
    service_id VARCHAR(128) NOT NULL,
    machine_id VARCHAR(64) DEFAULT '' NOT NULL,
    kind VARCHAR(32) DEFAULT 'pipeline' NOT NULL,
    engine VARCHAR(64) DEFAULT '' NOT NULL,
    port INTEGER,
    endpoint VARCHAR(255) DEFAULT '' NOT NULL,
    state VARCHAR(16) DEFAULT 'registered' NOT NULL,
    reg_info JSON NOT NULL,
    model_card_id VARCHAR(128),
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    CONSTRAINT uq_service_registry_id UNIQUE (service_id)
)
""".strip()
    op.execute(sa.text(service_old))
    op.execute(
        sa.text(
            f"""
INSERT INTO {SERVICE}_old (
    id, service_id, machine_id, kind, engine, port, endpoint, state,
    reg_info, model_card_id, created_at, updated_at
)
SELECT
    s.id, s.service_id, COALESCE(s.machine_id, ''), s.kind, s.engine, s.port,
    s.endpoint, s.state, s.reg_info,
    (
        SELECT d.model_card_id FROM {DEPLOYMENT} d
        WHERE d.machine_id = s.machine_id AND d.service_id = s.service_id
          AND d.model_card_id IS NOT NULL
        ORDER BY d.id DESC LIMIT 1
    ),
    s.created_at, s.updated_at
FROM {SERVICE} s
""".strip()
        )
    )
    op.execute(sa.text(f"DROP TABLE {SERVICE}"))
    op.execute(sa.text(f"ALTER TABLE {SERVICE}_old RENAME TO {SERVICE}"))

    deployment_old = f"""
CREATE TABLE {DEPLOYMENT}_old (
    id INTEGER NOT NULL PRIMARY KEY,
    machine_id VARCHAR(64) NOT NULL,
    model_card_id VARCHAR(128) NOT NULL,
    service_id VARCHAR(128) NOT NULL,
    startup_params JSON NOT NULL,
    collected_at DATETIME,
    agent_state VARCHAR(16) DEFAULT 'unregistered' NOT NULL,
    verified_at DATETIME,
    CONSTRAINT uq_model_deployment_triple UNIQUE (machine_id, model_card_id, service_id)
)
""".strip()
    op.execute(sa.text(deployment_old))
    op.execute(
        sa.text(
            f"""
INSERT INTO {DEPLOYMENT}_old (
    id, machine_id, model_card_id, service_id, startup_params,
    collected_at, agent_state, verified_at
)
SELECT
    id, machine_id, COALESCE(model_card_id, ''), service_id, startup_params,
    collected_at, agent_state, verified_at
FROM {DEPLOYMENT}
""".strip()
        )
    )
    op.execute(sa.text(f"DROP TABLE {DEPLOYMENT}"))
    op.execute(sa.text(f"ALTER TABLE {DEPLOYMENT}_old RENAME TO {DEPLOYMENT}"))
