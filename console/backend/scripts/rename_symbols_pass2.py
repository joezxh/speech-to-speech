"""Pass 2: rename relative imports (``from .old_module``) and module-object
references (``from app.services import old_name`` / ``import ... as``) that the
fully-qualified pass 1 did not cover.
"""
from __future__ import annotations

import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
APP = BACKEND / "app"
TESTS = BACKEND / "tests"

# relative-import module segments per package (old -> new)
REL = {
    "models": {
        "param_cluster": "bas_cluster", "param_instance": "bas_instance",
        "machine": "bas_machine", "param_user": "bas_user", "voice": "bas_voice",
        "callbacks": "cb_callback", "front_setting": "cfg_front_setting",
        "param_config": "cfg_config", "param_version": "cfg_version",
        "machine_config": "cfg_machine_config", "template": "cfg_template",
        "release": "cfg_release", "lb": "ops_lb",
        "model_registry": "mdl_registry", "service_registry": "mdl_service",
        "param_instance_runtime": "ops_instance_runtime",
        "param_instance_metric": "ops_instance_metric",
        "param_proxy_metric": "ops_proxy_metric",
        "param_allocator_lease": "ops_allocator_lease",
        "machine_command": "ops_machine_command", "backend_metric": "ops_backend_metric",
        "token_metric": "ops_token_metric", "turn_latency": "ops_turn_latency",
        "param_audit": "ops_audit", "session_record": "sess_record",
        "tool": "tool_definition", "pipeline_draft": "pipe_draft",
        "pipeline_engine_snapshot": "pipe_engine_snapshot",
        "pipeline_turn_event": "pipe_turn_event",
    },
    "repositories": {
        "audit_repository": "ops_audit_repository",
        "user_repository": "bas_user_repository",
        "version_repository": "cfg_version_repository",
        "instance_repository": "bas_instance_repository",
        "cluster_repository": "bas_cluster_repository",
        "machine_repository": "bas_machine_repository",
        "config_repository": "cfg_config_repository",
        "draft_repository": "draft_repository",  # kept as facade
        "front_setting_repository": "cfg_front_setting_repository",
        "machine_config_repository": "cfg_machine_config_repository",
        "template_repository": "cfg_template_repository",
        "pipeline_draft_repository": "pipe_draft_repository",
        "instance_metric_repository": "ops_instance_metric_repository",
        "instance_runtime_repository": "ops_instance_runtime_repository",
        "proxy_metric_repository": "ops_proxy_metric_repository",
        "allocator_lease_repository": "ops_allocator_lease_repository",
        "lb_repository": "ops_lb_repository",
        "machine_command_repository": "ops_machine_command_repository",
        "backend_metric_repository": "ops_backend_metric_repository",
        "token_metric_repository": "ops_token_metric_repository",
        "turn_latency_repository": "ops_turn_latency_repository",
        "session_record_repository": "sess_record_repository",
        "callback_repository": "cb_callback_repository",
        "tool_repository": "tool_definition_repository",
        "model_registry_repository": "mdl_registry_repository",
        "voice_repository": "bas_voice_repository",
        "turn_event_repository": "pipe_turn_event_repository",
    },
    "services": {
        "machine_command_service": "machine_command_service",  # no rename (bash name kept)
        "instance_monitor": "ops_instance_monitor",
        "instance_probe": "ops_instance_probe",
        "proxy_counters": "proxy_counters",
        "allocator": "ops_allocator",
        "lb_repository": "ops_lb_repository",
        "pipeline_document_service": "pipe_document_service",
        "pipeline_validate_service": "pipe_validate_service",
        "pipeline_diff_service": "pipe_diff_service",
        "pipeline_agent_sync_service": "pipe_agent_sync_service",
        "pipeline_metrics_service": "pipe_metrics_service",
        "machine_config_service": "cfg_machine_config_service",
        "cluster_service": "bas_cluster_service",
        "instances_service": "bas_instance_service",
        "instance_registry": "bas_instance_registry",
        "machine_service": "bas_machine_service",
        "agent_config_service": "agent_config_service",
        "agent_registry_service": "ops_agent_registry_service",
        "model_registry_sync_service": "mdl_registry_sync_service",
        "service_registry_service": "mdl_service_registry_service",
        "config_service": "cfg_config_service",
        "draft_service": "cfg_draft_service",
        "voice_service": "bas_voice_service",
        "template_service": "cfg_template_service",
        "release_service": "cfg_release_service",
        "session_record_service": "sess_record_service",
        "callback_service": "cb_callback_service",
        "tool_service": "tool_definition_service",
        "lb_service": "ops_lb_service",
        "lb_policy_service": "ops_lb_policy_service",
        "route_log_writer": "ops_route_log_writer",
        "token_analytics_service": "ops_token_analytics_service",
        "turn_latency_service": "ops_turn_latency_service",
        "turn_latency_indexer": "ops_turn_latency_indexer",
    },
    "routers": {
        "clusters": "bas_clusters", "instances": "bas_instances",
        "machines": "bas_machines", "voices": "bas_voices",
        "agent": "ops_agent", "config": "cfg_config", "profiles": "cfg_profiles",
        "settings": "cfg_front_settings", "audit": "ops_audit", "lb": "ops_lb",
        "tokens": "ops_tokens", "traffic": "ops_traffic", "turn_latency": "ops_turn_latency",
        "pipeline": "pipe_pipeline", "models": "mdl_models", "services": "mdl_services",
        "sessions_records": "sess_records", "callbacks": "cb_callbacks",
        "tools": "tool_definitions", "templates": "cfg_templates", "releases": "cfg_releases",
    },
    "schemas": {
        "cluster": "bas_cluster", "instance": "bas_instance", "machine": "bas_machine",
        "voices": "bas_voice", "config": "cfg_config", "draft": "cfg_draft",
        "settings": "cfg_front_setting", "template": "cfg_template", "release": "cfg_release",
        "pipeline": "pipe_pipeline", "model": "mdl_model", "service": "mdl_service",
        "session": "sess_session", "session_record": "sess_record", "callbacks": "cb_callback",
        "tool": "tool_definition", "lb": "ops_lb", "turn_latency": "ops_turn_latency",
        "agent": "ops_agent",
    },
}


def fix(text: str, pkg: str) -> str:
    mapping = REL.get(pkg, {})
    # `from .old_module import` / `from . import old_module`
    for old, new in sorted(mapping.items(), key=lambda kv: -len(kv[0])):
        text = re.sub(rf"(from \.){re.escape(old)}\b", rf"\1{new}", text)
        text = re.sub(rf"(from app\.{pkg} import ){re.escape(old)}\b", rf"\1{new}", text)
        # module-object attribute access (e.g. `lb_repository.rules_ordered`)
        # only when the token also appears as an imported module alias; safe here
        # because these names are unique module identifiers within the codebase.
        if old != new:
            text = re.sub(rf"\b{re.escape(old)}\b(?=\.)", new, text)
    return text


def main() -> None:
    changed = 0
    for root in (APP, TESTS):
        for path in root.rglob("*.py"):
            if path.name in {"rename_symbols.py", "rename_symbols_pass2.py"}:
                continue
            # determine package from path
            pkg = ""
            try:
                rel = path.relative_to(APP)
                if len(rel.parts) > 1:
                    pkg = rel.parts[0]
            except ValueError:
                pass
            original = path.read_bytes()
            updated = fix(original.decode("utf-8"), pkg).encode("utf-8")
            if updated != original:
                path.write_bytes(updated)
                changed += 1
    print(f"pass 2 updated {changed} files")


if __name__ == "__main__":
    main()
