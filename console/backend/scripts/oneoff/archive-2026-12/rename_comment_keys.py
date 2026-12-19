"""Rename table-name keys in app/models/comments.py after the schema rename."""
from __future__ import annotations

import re
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "app" / "models" / "comments.py"

TABLES = {
    "param_cluster": "bas_cluster", "param_instance": "bas_instance",
    "param_machine": "bas_machine", "param_user": "bas_user", "voices": "bas_voice",
    "param_config": "cfg_config", "param_version": "cfg_version",
    "param_front_setting": "cfg_front_setting", "param_machine_config": "cfg_machine_value",
    "param_machine_draft": "cfg_machine_draft",
    "param_agent_config_version": "cfg_agent_config_version",
    "param_template": "cfg_template", "param_release": "cfg_release",
    "pipeline_draft": "pipe_draft", "pipeline_engine_snapshot": "pipe_engine_snapshot",
    "pipeline_turn_event": "pipe_turn_event", "model_backend": "mdl_backend",
    "model_card": "mdl_card", "service_registry": "mdl_service",
    "model_deployment": "mdl_deployment", "param_machine_workload": "ops_workload",
    "param_instance_runtime": "ops_instance_runtime",
    "param_instance_metric": "ops_instance_metric", "param_proxy_metric": "ops_proxy_metric",
    "param_allocator_lease": "ops_allocator_lease", "param_lb_rule": "ops_lb_rule",
    "param_lb_affinity": "ops_lb_affinity", "param_lb_route_log": "ops_lb_route_log",
    "param_machine_command": "ops_machine_command", "param_backend_metric": "ops_backend_metric",
    "param_token_metric": "ops_token_metric", "turn_latency": "ops_turn_latency",
    "param_audit": "ops_audit", "param_session_record": "sess_record",
    "param_session_message": "sess_message", "param_session_clip": "sess_clip",
    "callback_target": "cb_target", "callback_delivery_log": "cb_delivery_log",
    "ai_console_tool": "tool_definition", "ai_console_calendar_event": "tool_calendar_event",
}


def main() -> None:
    text = PATH.read_text(encoding="utf-8")
    for old, new in sorted(TABLES.items(), key=lambda kv: -len(kv[0])):
        text = re.sub(rf'(?m)^(\s*)"{re.escape(old)}":', rf'\1"{new}":', text)
    PATH.write_text(text, encoding="utf-8")
    print("comment keys renamed")


if __name__ == "__main__":
    main()
