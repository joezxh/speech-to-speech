"""按五大业务模块统一数据库表前缀并合并模板体系。

Revision ID: 0056_schema_module_refactor
Revises: 0055_drop_legacy_pipe_draft
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0056_schema_module_refactor"
down_revision = "0055_drop_legacy_pipe_draft"
branch_labels = None
depends_on = None

RENAMES = {
    "meta_catalog_entry": "mdl_parameter_catalog",
    "bas_voice": "mdl_voice",
    "tool_definition": "sess_tool_definition",
    "tool_calendar_event": "sess_tool_calendar_event",
    "pipe_engine_snapshot": "ops_engine_snapshot",
    "pipe_turn_event": "sess_turn_event",
    "deploy_agent_sync_run": "ops_agent_sync_run",
    "cfg_template": "cfg_model_stage_template",
    "cfg_profile_doc": "cfg_profile_baseline",
    "pipe_pipeline_model": "cfg_pipeline_template_model",
    "pipe_pipeline_service": "cfg_pipeline_template_service",
}

PG_FK_RENAMES = [
    ("cfg_machine_value", "machine_id", "bas_machine", "fk_cfg_machine_value_machine_id_bas_machine"),
    ("cfg_machine_draft", "machine_id", "bas_machine", "fk_cfg_machine_draft_machine_id_bas_machine"),
    ("cfg_agent_config_version", "machine_id", "bas_machine", "fk_cfg_agent_config_version_machine_id_bas_machine"),
    ("ops_engine_snapshot", "machine_id", "bas_machine", "fk_pipe_engine_snapshot_machine_id_bas_machine"),
    ("sess_record", "user_id", "bas_user", "fk_sess_record_user_id_bas_user"),
    ("sess_record", "instance_id", "bas_instance", "fk_sess_record_instance_id_bas_instance"),
    ("cfg_pipeline_template_model", "pipeline_id", "cfg_pipeline_template", "fk_pipe_pipeline_model_pipeline_id_pipe_pipeline"),
    ("cfg_pipeline_template_model", "model_id", "mdl_card", "fk_pipe_pipeline_model_model_id_mdl_card"),
    ("cfg_pipeline_template_service", "pipeline_id", "cfg_pipeline_template", "fk_pipe_pipeline_service_pipeline_id_pipe_pipeline"),
    ("cfg_pipeline_template_service", "service_id", "mdl_service", "fk_pipe_pipeline_service_service_id_mdl_service"),
]


def _is_offline() -> bool:
    from alembic import context

    return context.is_offline_mode()


def _is_sqlite() -> bool:
    return op.get_bind().dialect.name == "sqlite"


def _table_exists(name: str) -> bool:
    if _is_offline():
        return True
    bind = op.get_bind()
    return name in sa.inspect(bind).get_table_names()


def _rename(source: str, target: str) -> None:
    if _is_offline():
        # Render renames unconditionally: offline SQL starts from the known 0055
        # state, where the source name exists and the target name does not.
        op.execute(f'ALTER TABLE "{source}" RENAME TO "{target}"')
        return
    if _table_exists(source) and not _table_exists(target):
        op.execute(f'ALTER TABLE "{source}" RENAME TO "{target}"')


def upgrade() -> None:
    op.add_column("cfg_config", sa.Column("env_name", sa.String(64), nullable=False, server_default=""))
    op.add_column("cfg_config", sa.Column("param_type", sa.String(16), nullable=False, server_default="string"))
    op.add_column("cfg_config", sa.Column("choices_json", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("cfg_config", sa.Column("minimum", sa.Float(), nullable=True))
    op.add_column("cfg_config", sa.Column("maximum", sa.Float(), nullable=True))
    op.add_column("cfg_config", sa.Column("stage", sa.String(32), nullable=False, server_default=""))

    if not _is_offline():
        op.execute(
            """
            UPDATE cfg_config
            SET env_name = COALESCE((SELECT m.env_name FROM meta_catalog_console_entry m
                WHERE m.name = cfg_config.config_key AND m.is_deleted = FALSE), ''),
                param_type = COALESCE((SELECT m.param_type FROM meta_catalog_console_entry m
                WHERE m.name = cfg_config.config_key AND m.is_deleted = FALSE), 'string'),
                choices_json = COALESCE((SELECT m.choices_json FROM meta_catalog_console_entry m
                WHERE m.name = cfg_config.config_key AND m.is_deleted = FALSE), '[]'),
                minimum = (SELECT m.minimum FROM meta_catalog_console_entry m
                WHERE m.name = cfg_config.config_key AND m.is_deleted = FALSE),
                maximum = (SELECT m.maximum FROM meta_catalog_console_entry m
                WHERE m.name = cfg_config.config_key AND m.is_deleted = FALSE),
                stage = COALESCE((SELECT m.stage FROM meta_catalog_console_entry m
                WHERE m.name = cfg_config.config_key AND m.is_deleted = FALSE), '')
            """
        )
        op.execute(
            """
            INSERT INTO cfg_config (
                config_key, value, description, restart_required, updated_by,
                created_at, updated_at, env_name, param_type, choices_json,
                minimum, maximum, stage
            )
            SELECT m.name, COALESCE(c.value, ''), COALESCE(m.what, ''),
                CASE WHEN m.effect = 'startup' THEN TRUE ELSE FALSE END,
                '', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP,
                m.env_name, m.param_type, m.choices_json, m.minimum, m.maximum, m.stage
            FROM meta_catalog_console_entry m
            LEFT JOIN cfg_config c ON c.config_key = m.name
            WHERE m.is_deleted = FALSE
              AND NOT EXISTS (SELECT 1 FROM cfg_config c2 WHERE c2.config_key = m.name)
            """
        )

    for source, target in RENAMES.items():
        _rename(source, target)

    if _is_offline() or _table_exists("pipe_pipeline"):
        op.execute("CREATE TABLE cfg_pipeline_template AS SELECT * FROM pipe_pipeline WHERE is_template = TRUE")
        op.execute("DELETE FROM pipe_pipeline WHERE is_template = TRUE")
        _rename("pipe_pipeline", "cfg_pipeline_instance")

    op.create_table(
        "sess_tool_call",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("session_id", sa.Integer, sa.ForeignKey("sess_record.id", ondelete="CASCADE"), nullable=False),
        sa.Column("message_id", sa.Integer, sa.ForeignKey("sess_message.id", ondelete="SET NULL"), nullable=True),
        sa.Column("tool_name", sa.String(128), nullable=False),
        sa.Column("arguments_json", sa.JSON, nullable=False, server_default="{}"),
        sa.Column("result_json", sa.JSON, nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("error", sa.Text, nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_sess_tool_call_session_id", "sess_tool_call", ["session_id"])
    op.create_index("ix_sess_tool_call_message_id", "sess_tool_call", ["message_id"])

    if _is_offline() or _table_exists("cfg_front_setting"):
        op.drop_table("cfg_front_setting")
    if _is_offline() or _table_exists("meta_catalog_console_entry"):
        op.drop_table("meta_catalog_console_entry")

    if not _is_sqlite():
        op.execute("ALTER TABLE cfg_pipeline_template ADD CONSTRAINT cfg_pipeline_template_pkey PRIMARY KEY (id)")
        op.execute("CREATE UNIQUE INDEX uq_cfg_pipeline_template_name ON cfg_pipeline_template (name)")
        op.execute("CREATE UNIQUE INDEX uq_cfg_pipeline_template_profile ON cfg_pipeline_template (profile)")
        for child, col, parent, old_name in PG_FK_RENAMES:
            new_name = f"fk_{child}_{col}_{parent}"
            if new_name == old_name:
                continue
            op.execute(f'ALTER TABLE "{child}" RENAME CONSTRAINT "{old_name}" TO "{new_name}"')


def downgrade() -> None:
    if not _is_sqlite():
        for child, col, parent, old_name in reversed(PG_FK_RENAMES):
            new_name = f"fk_{child}_{col}_{parent}"
            if new_name == old_name:
                continue
            op.execute(f'ALTER TABLE "{child}" RENAME CONSTRAINT "{new_name}" TO "{old_name}"')
        op.execute("DROP INDEX IF EXISTS uq_cfg_pipeline_template_profile")
        op.execute("DROP INDEX IF EXISTS uq_cfg_pipeline_template_name")
        op.execute("ALTER TABLE cfg_pipeline_template DROP CONSTRAINT cfg_pipeline_template_pkey")

    if _table_exists("sess_tool_call"):
        op.drop_index("ix_sess_tool_call_message_id", table_name="sess_tool_call")
        op.drop_index("ix_sess_tool_call_session_id", table_name="sess_tool_call")
        op.drop_table("sess_tool_call")
    for column in ("stage", "maximum", "minimum", "choices_json", "param_type", "env_name"):
        if _column_exists("cfg_config", column):
            op.drop_column("cfg_config", column)

    op.create_table(
        "cfg_front_setting",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("config_key", sa.String(128), nullable=False),
        sa.Column("value", sa.String(2048), nullable=False, server_default=""),
        sa.Column("updated_by", sa.String(64), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("config_key", name="uq_param_front_setting_key"),
    )
    op.create_table(
        "meta_catalog_console_entry",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("stage", sa.String(64), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("source", sa.String(16), nullable=False, server_default="console"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    if _table_exists("cfg_pipeline_instance") and _table_exists("cfg_pipeline_template"):
        op.execute("INSERT INTO cfg_pipeline_instance SELECT * FROM cfg_pipeline_template")
        op.drop_table("cfg_pipeline_template")
        _rename("cfg_pipeline_instance", "pipe_pipeline")

    for source, target in reversed(RENAMES.items()):
        _rename(target, source)
