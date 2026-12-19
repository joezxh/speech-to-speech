"""Pass 4: rename module objects imported from a package with `as` aliases."""
from __future__ import annotations

import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
APP = BACKEND / "app"
TESTS = BACKEND / "tests"

REPO = {
    "model_registry_repository": "mdl_registry_repository",
    "lb_repository": "ops_lb_repository",
    "turn_latency_repository": "ops_turn_latency_repository",
    "backend_metric_repository": "ops_backend_metric_repository",
    "audit_repository": "ops_audit_repository",
    "user_repository": "bas_user_repository",
    "version_repository": "cfg_version_repository",
    "instance_repository": "bas_instance_repository",
    "cluster_repository": "bas_cluster_repository",
    "machine_repository": "bas_machine_repository",
    "config_repository": "cfg_config_repository",
    "template_repository": "cfg_template_repository",
    "session_record_repository": "sess_record_repository",
    "callback_repository": "cb_callback_repository",
    "tool_repository": "tool_definition_repository",
    "voice_repository": "bas_voice_repository",
    "instance_metric_repository": "ops_instance_metric_repository",
    "instance_runtime_repository": "ops_instance_runtime_repository",
    "proxy_metric_repository": "ops_proxy_metric_repository",
    "allocator_lease_repository": "ops_allocator_lease_repository",
    "machine_command_repository": "ops_machine_command_repository",
    "machine_config_repository": "cfg_machine_config_repository",
    "pipeline_draft_repository": "pipe_draft_repository",
    "turn_event_repository": "pipe_turn_event_repository",
    "token_metric_repository": "ops_token_metric_repository",
    "front_setting_repository": "cfg_front_setting_repository",
}
SERVICE = {
    "param_schema_service": "cfg_param_schema_service",
    "instance_monitor": "ops_instance_monitor", "instance_seed": "bas_instance_seed",
    "instance_probe": "ops_instance_probe", "instance_registry": "bas_instance_registry",
    "route_log_writer": "ops_route_log_writer", "turn_latency_indexer": "ops_turn_latency_indexer",
    "agent_registry_service": "ops_agent_registry_service",
    "pipeline_document_service": "pipe_document_service", "pipeline_diff_service": "pipe_diff_service",
    "pipeline_validate_service": "pipe_validate_service", "pipeline_agent_sync_service": "pipe_agent_sync_service",
    "pipeline_metrics_service": "pipe_metrics_service",
    "model_registry_sync_service": "mdl_registry_sync_service",
    "service_registry_service": "mdl_service_registry_service",
    "machine_config_service": "cfg_machine_config_service", "config_service": "cfg_config_service",
    "draft_service": "cfg_draft_service", "voice_service": "bas_voice_service",
    "template_service": "cfg_template_service", "release_service": "cfg_release_service",
    "cluster_service": "bas_cluster_service", "instances_service": "bas_instance_service",
    "machine_service": "bas_machine_service", "session_record_service": "sess_record_service",
    "callback_service": "cb_callback_service", "tool_service": "tool_definition_service",
    "lb_service": "ops_lb_service", "lb_policy_service": "ops_lb_policy_service",
    "token_analytics_service": "ops_token_analytics_service", "turn_latency_service": "ops_turn_latency_service",
    "allocator": "ops_allocator", "allocator_store": "ops_allocator_store",
    "db_allocator_store": "ops_db_allocator_store", "front_setting_service": "cfg_front_setting_service",
}


def fix(text: str) -> str:
    for pkg, mapping in (("repositories", REPO), ("services", SERVICE)):
        for old, new in sorted(mapping.items(), key=lambda kv: -len(kv[0])):
            if old == new:
                continue
            pattern = rf"(from app\.{pkg} import\s+){re.escape(old)}\b(\s+as\s+\w+|\s*,|\s*$|\s*\))"
            text = re.sub(pattern, lambda m: m.group(1) + new + m.group(2), text, flags=re.MULTILINE)
    return text


def main() -> None:
    changed = 0
    for root in (APP, TESTS):
        for path in root.rglob("*.py"):
            if path.name.startswith("rename_"):
                continue
            original = path.read_bytes()
            updated = fix(original.decode("utf-8")).encode("utf-8")
            if updated != original:
                path.write_bytes(updated)
                changed += 1
    print(f"pass 4 updated {changed} files")


if __name__ == "__main__":
    main()
