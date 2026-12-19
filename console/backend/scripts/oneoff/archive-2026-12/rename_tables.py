"""Rename ORM table names to module-prefixed names (2026-11-29 normalization).

Byte-preserving: uses read_bytes/write_bytes so CRLF files stay CRLF.
Only the exact ``__tablename__ = "old"`` literal is touched; comments and
migration files are deliberately left alone (historical migrations are
immutable — a new 0030 migration performs the DDL rename).
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "app" / "models"

MAPPING = {
    # bas_ — basic entities
    "param_cluster": "bas_cluster",
    "param_instance": "bas_instance",
    "param_machine": "bas_machine",
    "param_user": "bas_user",
    "voices": "bas_voice",
    # cfg_ — configuration
    "param_config": "cfg_config",
    "param_version": "cfg_version",
    "param_front_setting": "cfg_front_setting",
    "param_machine_config": "cfg_machine_value",
    "param_machine_draft": "cfg_machine_draft",
    "param_agent_config_version": "cfg_agent_config_version",
    "param_template": "cfg_template",
    "param_release": "cfg_release",
    # pipe_ — pipeline
    "pipeline_draft": "pipe_draft",
    "pipeline_engine_snapshot": "pipe_engine_snapshot",
    "pipeline_turn_event": "pipe_turn_event",
    # mdl_ — model / service registry
    "model_backend": "mdl_backend",
    "model_card": "mdl_card",
    "service_registry": "mdl_service",
    "model_deployment": "mdl_deployment",
    # ops_ — operations / telemetry
    "param_machine_workload": "ops_workload",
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
    # sess_ — sessions
    "param_session_record": "sess_record",
    "param_session_message": "sess_message",
    "param_session_clip": "sess_clip",
    # cb_ — callbacks
    "callback_target": "cb_target",
    "callback_delivery_log": "cb_delivery_log",
    # tool_ — console tools
    "ai_console_tool": "tool_definition",
    "ai_console_calendar_event": "tool_calendar_event",
}


def main() -> None:
    touched: list[str] = []
    for path in sorted(ROOT.glob("*.py")):
        original = path.read_bytes()
        text = original.decode("utf-8")
        updated = text
        for old, new in MAPPING.items():
            updated = updated.replace(f'__tablename__ = "{old}"', f'__tablename__ = "{new}"')
        if updated != text:
            path.write_bytes(updated.encode("utf-8"))
            touched.append(path.name)
    print(f"renamed table declarations in {len(touched)} model files:")
    for name in touched:
        print(f"  {name}")


if __name__ == "__main__":
    main()
