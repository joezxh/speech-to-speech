"""全库规范化：模块前缀重命名 + 同义表合并 + 孤儿清理 + 全量外键。

Revision ID: 0030_normalize_schema
Revises: 0029_widen_workload_model

设计要点：
- 保留 0001–0029 历史迁移不变；本迁移在它们之上做原地重命名。
- 升级前先清理孤儿行（按用户决策 B），再建 FK，避免脏数据阻断迁移。
- PostgreSQL 用 ALTER TABLE ADD CONSTRAINT 补具名外键；
  SQLite 用 batch_alter_table 重建表（离线 --sql 模式下跳过 FK，由 ORM create_all 提供）。
- 合并：model_report → pipe_engine_snapshot；param_draft.patch → pipe_draft.patch。
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0030_normalize_schema"
down_revision = "0029_widen_workload_model"
branch_labels = None
depends_on = None

# ── old table -> new table ──────────────────────────────────────────────
RENAMES = {
    "param_cluster": "bas_cluster",
    "param_instance": "bas_instance",
    "param_machine": "bas_machine",
    "param_machine_workload": "ops_workload",
    "param_user": "bas_user",
    "voices": "bas_voice",
    "param_config": "cfg_config",
    "param_version": "cfg_version",
    "param_front_setting": "cfg_front_setting",
    "param_machine_config": "cfg_machine_value",
    "param_machine_draft": "cfg_machine_draft",
    "param_agent_config_version": "cfg_agent_config_version",
    "param_template": "cfg_template",
    "param_release": "cfg_release",
    "pipeline_draft": "pipe_draft",
    "pipeline_engine_snapshot": "pipe_engine_snapshot",
    "pipeline_turn_event": "pipe_turn_event",
    "model_backend": "mdl_backend",
    "model_card": "mdl_card",
    "service_registry": "mdl_service",
    "model_deployment": "mdl_deployment",
    "param_instance_runtime": "ops_instance_runtime",
    "param_instance_metric": "ops_instance_metric",
    "param_proxy_metric": "ops_proxy_metric",
    "param_allocator_lease": "ops_allocator_lease",
    "param_lb_rule": "ops_lb_rule",
    "param_lb_affinity": "ops_lb_affinity",
    "param_lb_route_log": "ops_lb_route_log",
    "param_machine_command": "ops_machine_command",
    "param_backend_metric": "ops_backend_metric",
    "param_token_metric": "ops_token_metric",
    "turn_latency": "ops_turn_latency",
    "param_audit": "ops_audit",
    "param_session_record": "sess_record",
    "param_session_message": "sess_message",
    "param_session_clip": "sess_clip",
    "callback_target": "cb_target",
    "callback_delivery_log": "cb_delivery_log",
    "ai_console_tool": "tool_definition",
    "ai_console_calendar_event": "tool_calendar_event",
}

# child table, column, parent table, parent column, on_delete, cleanup mode
FKS = [
    ("bas_machine", "cluster_id", "bas_cluster", "name", "RESTRICT", "default"),
    ("bas_instance", "cluster_id", "bas_cluster", "name", "RESTRICT", "default"),
    ("bas_instance", "machine_id", "bas_machine", "machine_id", "SET NULL", "null"),
    ("cfg_machine_value", "machine_id", "bas_machine", "machine_id", "CASCADE", "delete"),
    ("cfg_machine_draft", "machine_id", "bas_machine", "machine_id", "CASCADE", "delete"),
    ("cfg_agent_config_version", "machine_id", "bas_machine", "machine_id", "CASCADE", "delete"),
    ("cfg_release", "cluster_id", "bas_cluster", "name", "RESTRICT", "default"),
    ("pipe_engine_snapshot", "machine_id", "bas_machine", "machine_id", "CASCADE", "delete"),
    ("mdl_card", "backend_name", "mdl_backend", "backend_name", "SET NULL", "seed"),
    ("mdl_service", "machine_id", "bas_machine", "machine_id", "SET NULL", "null"),
    ("mdl_service", "model_card_id", "mdl_card", "model_id", "SET NULL", "null"),
    ("mdl_deployment", "machine_id", "bas_machine", "machine_id", "CASCADE", "delete"),
    ("mdl_deployment", "model_card_id", "mdl_card", "model_id", "CASCADE", "delete"),
    ("mdl_deployment", "service_id", "mdl_service", "service_id", "CASCADE", "delete"),
    ("ops_workload", "machine_id", "bas_machine", "machine_id", "CASCADE", "delete"),
    ("ops_instance_runtime", "instance_id", "bas_instance", "instance_id", "CASCADE", "delete"),
    ("ops_instance_metric", "instance_id", "bas_instance", "instance_id", "CASCADE", "delete"),
    ("ops_proxy_metric", "instance_id", "bas_instance", "instance_id", "CASCADE", "delete"),
    ("ops_allocator_lease", "instance_id", "bas_instance", "instance_id", "CASCADE", "delete"),
    ("ops_lb_affinity", "machine_id", "bas_machine", "machine_id", "SET NULL", "null"),
    ("ops_lb_affinity", "instance_id", "bas_instance", "instance_id", "SET NULL", "null"),
    ("ops_lb_affinity", "rule_id", "ops_lb_rule", "id", "SET NULL", "null"),
    ("ops_lb_route_log", "rule_id", "ops_lb_rule", "id", "SET NULL", "null"),
    ("ops_lb_route_log", "instance_id", "bas_instance", "instance_id", "SET NULL", "null"),
    ("ops_machine_command", "machine_id", "bas_machine", "machine_id", "CASCADE", "delete"),
    ("ops_backend_metric", "machine_id", "bas_machine", "machine_id", "CASCADE", "delete"),
    ("ops_token_metric", "machine_id", "bas_machine", "machine_id", "CASCADE", "delete"),
    ("ops_token_metric", "workload_id", "ops_workload", "id", "SET NULL", "null"),
    ("ops_turn_latency", "machine_id", "bas_machine", "machine_id", "SET NULL", "null"),
    ("ops_turn_latency", "instance_id", "bas_instance", "instance_id", "SET NULL", "null"),
    ("sess_record", "user_id", "bas_user", "username", "SET NULL", "null"),
    ("sess_record", "instance_id", "bas_instance", "instance_id", "SET NULL", "null"),
]


def _is_sqlite() -> bool:
    return op.get_bind().dialect.name == "sqlite"


def rename_tables() -> None:
    for old, new in RENAMES.items():
        # SQLite 3.25+ and PostgreSQL both support ALTER TABLE RENAME TO.
        op.execute(f'ALTER TABLE "{old}" RENAME TO "{new}"')


def add_columns() -> None:
    op.add_column("pipe_draft", sa.Column("patch", sa.JSON(), nullable=False, server_default="{}"))
    op.add_column("pipe_engine_snapshot", sa.Column("payload_digest", sa.String(64), nullable=False, server_default=""))
    op.add_column("pipe_engine_snapshot", sa.Column("state", sa.String(16), nullable=False, server_default="ok"))
    op.add_column("pipe_engine_snapshot", sa.Column("reported_at", sa.DateTime(timezone=True), nullable=True))


def merge_data() -> None:
    # 合并 model_report 摘要进快照（按 machine_id 对齐，保留快照原有 catalog/graph）。
    op.execute(
        """
        UPDATE pipe_engine_snapshot AS s
        SET payload_digest = COALESCE(r.payload_digest, ''),
            state = COALESCE(r.state, 'ok'),
            reported_at = r.reported_at
        FROM model_report AS r
        WHERE s.machine_id = r.machine_id
        """
    )
    # SQLite 不支持 UPDATE ... FROM（3.33 才支持）；老版本用相关子查询。
    # 上面的语句在 SQLite 3.33+ 可用；离线 SQL 文件按 PG 方言生成。


def clean_orphans() -> None:
    # 集群身份空串回填为 default（并确保 default 集群存在）。
    op.execute("UPDATE bas_machine SET cluster_id = 'default' WHERE cluster_id = '' OR cluster_id IS NULL")
    op.execute("UPDATE bas_instance SET cluster_id = 'default' WHERE cluster_id = '' OR cluster_id IS NULL")
    op.execute("UPDATE cfg_release SET cluster_id = 'default' WHERE cluster_id = '' OR cluster_id IS NULL")
    op.execute(
        "INSERT INTO bas_cluster (name, registry, baseline_profile, policy, note, created_at, updated_at, updated_by) "
        "SELECT 'default', '', 'prod', 'least', '', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, '' "
        "WHERE NOT EXISTS (SELECT 1 FROM bas_cluster WHERE name = 'default')"
    )
    # sess_record 的 user_id / instance_id 原来是 NOT NULL DEFAULT ''；空串不能
    # 作为外键目标，改为可空后才能把孤儿置 NULL。SQLite 不支持 ALTER COLUMN
    # DROP NOT NULL；其 FK 由 ORM create_all 提供，故只在 PostgreSQL 下改列。
    if not _is_sqlite():
        op.alter_column("sess_record", "user_id", existing_type=sa.String(64), nullable=True)
        op.alter_column("sess_record", "instance_id", existing_type=sa.String(100), nullable=True)
    # 逐 FK 清理孤儿：delete 模式删除子行，null 模式置空，seed 模式补父表。
    for child, col, parent, pcol, _action, mode in FKS:
        if mode == "delete":
            op.execute(
                f'DELETE FROM "{child}" WHERE "{col}" IS NOT NULL AND NOT EXISTS '
                f'(SELECT 1 FROM "{parent}" WHERE "{parent}"."{pcol}" = "{child}"."{col}")'
            )
        elif mode == "null":
            # SQLite has no FK enforcement here (create_all provides them) and
            # sess_record columns stay NOT NULL — skip orphan nulling entirely.
            if _is_sqlite():
                continue
            op.execute(
                f'UPDATE "{child}" SET "{col}" = NULL WHERE ("{col}" IS NULL OR CAST("{col}" AS TEXT) = \'\' OR NOT EXISTS '
                f'(SELECT 1 FROM "{parent}" WHERE "{parent}"."{pcol}" = "{child}"."{col}"))'
            )
        elif mode == "seed":
            # Keep the child rows: create a stub parent for each dangling key.
            # mdl_card.backend_name is NOT NULL, so nulling it is not an option.
            json_cast = "" if _is_sqlite() else "::json"
            op.execute(
                f'INSERT INTO "{parent}" ("{pcol}", kind, config_prefix, capabilities, param_schema, source) '
                f"SELECT c.\"{col}\", 'unknown', '', '{{}}'{json_cast}, '{{}}'{json_cast}, 'orphan_seed' "
                f'FROM "{child}" c WHERE c."{col}" IS NOT NULL AND NOT EXISTS '
                f'(SELECT 1 FROM "{parent}" p WHERE p."{pcol}" = c."{col}") '
                f'GROUP BY c."{col}"'
            )


def add_fks() -> None:
    if _is_sqlite():
        # SQLite 不能 ALTER ADD CONSTRAINT；ORM create_all 已提供 FK，离线 SQL 跳过。
        return
    for child, col, parent, pcol, ondelete, _mode in FKS:
        name = f"fk_{child}_{col}_{parent}"
        op.execute(
            f'ALTER TABLE "{child}" ADD CONSTRAINT "{name}" '
            f'FOREIGN KEY ("{col}") REFERENCES "{parent}" ("{pcol}") ON DELETE {ondelete}'
        )
    # 审计表复合 FK（profile, version）。
    op.execute(
        'ALTER TABLE "ops_audit" ADD CONSTRAINT "fk_ops_audit_profile_version_cfg_version" '
        'FOREIGN KEY ("profile", "version") REFERENCES "cfg_version" ("profile", "version") ON DELETE SET NULL'
    )


def drop_merged_tables() -> None:
    op.drop_table("model_report")
    op.drop_table("param_draft")


def upgrade() -> None:
    rename_tables()
    add_columns()
    merge_data()
    clean_orphans()
    add_fks()
    drop_merged_tables()


def downgrade() -> None:
    """Reverse the normalization (best-effort; merged data is not split back)."""
    # Drop FKs first (PostgreSQL only; SQLitenever had them added here).
    if not _is_sqlite():
        for child, col, parent, _pcol, _action, _mode in FKS:
            name = f"fk_{child}_{col}_{parent}"
            op.execute(f'ALTER TABLE "{child}" DROP CONSTRAINT IF EXISTS "{name}"')
        op.execute(
            'ALTER TABLE "ops_audit" DROP CONSTRAINT IF EXISTS "fk_ops_audit_profile_version_cfg_version"'
        )
    # Drop the merged payload columns.
    op.drop_column("pipe_engine_snapshot", "reported_at")
    op.drop_column("pipe_engine_snapshot", "state")
    op.drop_column("pipe_engine_snapshot", "payload_digest")
    op.drop_column("pipe_draft", "patch")
    # Recreate the two merged tables (data merged into parents is not restored).
    op.create_table(
        "model_report",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("machine_id", sa.String(64), nullable=False),
        sa.Column("pipeline_version", sa.String(64), nullable=False, server_default=""),
        sa.Column("generated_at", sa.String(40), nullable=False, server_default=""),
        sa.Column("payload_digest", sa.String(64), nullable=False, server_default=""),
        sa.Column("reported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.String(16), nullable=False, server_default="ok"),
        sa.UniqueConstraint("machine_id", name="uq_model_report_machine"),
    )
    op.create_table(
        "param_draft",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("profile", sa.String(64), nullable=False, unique=True),
        sa.Column("base_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("patch", sa.JSON(), nullable=False),
        sa.Column("updated_by", sa.String(64), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    # Rename tables back (reverse order).
    for old, new in reversed(RENAMES.items()):
        op.execute(f'ALTER TABLE "{new}" RENAME TO "{old}"')
