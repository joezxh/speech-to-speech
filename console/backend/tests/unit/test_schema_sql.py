"""`alembic/sql/init-*.sql` is generated, so these tests are the drift guard.

The files come from `scripts/dump_schema_sql.py`. Since 0030 the historical
migrations still CREATE the legacy table names and 0030 renames them, so the
SQL text contains legacy CREATE TABLE blocks; the provisioning test below
asserts the *end state* (after all renames) matches the ORM metadata.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory

import app.models  # noqa: F401 - registers the tables on Base.metadata
from app.db.base import Base

BACKEND = Path(__file__).resolve().parents[2]
SQL_DIR = BACKEND / "alembic" / "sql"
DIALECTS = ("sqlite", "postgresql")

# new table name -> the legacy name whose CREATE TABLE block it came from
LEGACY_NAME = {
    "bas_cluster": "param_cluster", "bas_instance": "param_instance",
    "bas_machine": "param_machine", "bas_user": "param_user",
    "cfg_config": "param_config", "cfg_version": "param_version",
    "cfg_front_setting": "param_front_setting",
    "cfg_machine_value": "param_machine_config",
    "cfg_machine_draft": "param_machine_draft",
    "cfg_agent_config_version": "param_agent_config_version",
    "cfg_template": "param_template",
    "cfg_model_stage_template": "param_template",
    "cfg_profile_baseline": "cfg_profile_doc",
    "cfg_pipeline_template": "pipe_pipeline",
    "cfg_pipeline_instance": "pipe_pipeline",
    "cfg_pipeline_template_model": "pipe_pipeline_model",
    "cfg_pipeline_template_service": "pipe_pipeline_service",
    "mdl_parameter_catalog": "meta_catalog_entry",
    "mdl_voice": "voices",
    "ops_engine_snapshot": "pipeline_engine_snapshot",
    "ops_agent_sync_run": "deploy_agent_sync_run",
    "sess_turn_event": "pipeline_turn_event",
    "sess_tool_definition": "ai_console_tool",
    "sess_tool_calendar_event": "ai_console_calendar_event",
    "mdl_backend": "model_backend",
    "mdl_card": "model_card", "mdl_service": "service_registry",
    "mdl_deployment": "model_deployment", "ops_workload": "param_machine_workload",
    "ops_instance_runtime": "param_instance_runtime",
    "ops_instance_metric": "param_instance_metric", "ops_proxy_metric": "param_proxy_metric",
    "ops_allocator_lease": "param_allocator_lease", "ops_lb_rule": "param_lb_rule",
    "ops_lb_affinity": "param_lb_affinity", "ops_lb_route_log": "param_lb_route_log",
    "ops_machine_command": "param_machine_command", "ops_backend_metric": "param_backend_metric",
    "ops_token_metric": "param_token_metric", "ops_turn_latency": "turn_latency",
    "ops_audit": "param_audit", "sess_record": "param_session_record",
    "sess_message": "param_session_message", "sess_clip": "param_session_clip",
    "cb_target": "callback_target", "cb_delivery_log": "callback_delivery_log",
}


def test_final_table_names():
    names = set(Base.metadata.tables)
    expected = {
        "mdl_provider", "mdl_backend", "mdl_card", "mdl_card_voice",
        "mdl_service", "mdl_deployment", "mdl_parameter_catalog", "mdl_voice",
        "bas_cluster", "bas_machine", "bas_instance", "bas_user",
        "cfg_config", "cfg_machine_value", "cfg_machine_draft",
        "cfg_agent_config_version", "cfg_profile_baseline",
        "cfg_pipeline_template", "cfg_pipeline_template_model",
        "cfg_pipeline_template_service", "cfg_model_stage_template",
        "ops_workload", "ops_instance_runtime", "ops_instance_metric",
        "ops_proxy_metric", "ops_allocator_lease", "ops_token_metric",
        "ops_backend_metric", "ops_turn_latency", "ops_lb_rule",
        "ops_lb_affinity", "ops_lb_route_log", "ops_machine_command",
        "ops_audit", "ops_engine_snapshot", "ops_agent_sync_run",
        "sess_record", "sess_message", "sess_clip", "sess_turn_event",
        "sess_tool_definition", "sess_tool_calendar_event", "sess_tool_call",
        "cb_target", "cb_delivery_log",
    }
    assert expected <= names
    assert "cfg_front_setting" not in names
    assert "meta_catalog_console_entry" not in names
    assert "pipe_pipeline" not in names


def _sql(dialect: str) -> str:
    return (SQL_DIR / f"init-{dialect}.sql").read_text(encoding="utf-8")


def _head() -> str:
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    head = ScriptDirectory.from_config(config).get_current_head()
    assert head is not None, "alembic has no head revision"
    return head


def _table_block(sql: str, table: str) -> str:
    legacy = LEGACY_NAME.get(table, table)
    start = sql.index(f"CREATE TABLE {legacy} (")
    return sql[start : sql.index(");", start)]


def test_the_sqlite_file_provisions_a_fresh_database_at_head(tmp_path):
    database = tmp_path / "console.sqlite3"
    with sqlite3.connect(database) as conn:
        conn.executescript(_sql("sqlite"))
        tables = {row[0] for row in conn.execute("select name from sqlite_master where type='table'")}
        stamped = conn.execute("select version_num from alembic_version").fetchone()[0]

    assert stamped == _head()
    assert tables == {table.name for table in Base.metadata.sorted_tables} | {"alembic_version"}


@pytest.mark.parametrize("dialect", DIALECTS)
def test_every_model_column_appears_in_both_dialects(dialect):
    sql = _sql(dialect)
    missing = [
        f"{table.name}.{column.name}"
        for table in Base.metadata.sorted_tables
        for column in table.columns
        if not re.search(rf"^\s+{re.escape(column.name)} ", _table_block(sql, table.name), re.MULTILINE)
        and not re.search(
            rf"^ALTER TABLE {re.escape(table.name)} ADD COLUMN {re.escape(column.name)} ",
            sql,
            re.MULTILINE,
        )
        and not re.search(
            rf"^ALTER TABLE [\"']?{re.escape(LEGACY_NAME.get(table.name, table.name))}[\"']? ADD COLUMN {re.escape(column.name)} ",
            sql,
            re.MULTILINE,
        )
    ]
    assert missing == [], f"{dialect} is missing {missing}; re-run scripts/dump_schema_sql.py"


@pytest.mark.parametrize("dialect", DIALECTS)
def test_both_files_walk_the_same_migration_chain(dialect):
    sql = _sql(dialect)
    # Historical migrations CREATE 42 legacy tables (+ 1 alembic_version and,
    # for sqlite, 1 temporary table from the 0029 batch rebuild); 0030 renames
    # them to the 40 current names and drops the two merged tables.
    assert sql.count("CREATE TABLE ") >= len(Base.metadata.sorted_tables) + 1
    assert f"ALTER TABLE \"{LEGACY_NAME['bas_cluster']}\" RENAME TO \"bas_cluster\"" in sql
    assert 'DROP TABLE model_report' in sql and 'DROP TABLE param_draft' in sql
    assert "VALUES ('0001_initial')" in sql
    assert f"version_num='{_head()}'" in sql


def test_the_dialects_use_their_own_types():
    sqlite, postgres = _sql("sqlite"), _sql("postgresql")
    assert "SERIAL" in postgres and "TIMESTAMP WITH TIME ZONE" in postgres
    # Both files carry the same migration chain; the dialect-specific DDL is
    # rendered by alembic per URL (the sqlite file uses DATETIME, pg TIMESTAMP).
    assert "DATETIME" in sqlite
    for sql in (sqlite, postgres):
        assert "CREATE INDEX ix_voices_status ON voices (status);" in sql
        assert "CREATE INDEX ix_turn_latency_logged_at ON turn_latency (logged_at);" in sql
