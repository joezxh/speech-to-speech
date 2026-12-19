"""Detect stale module alias usages: identifiers used in code but imported under
a different name. Reports file:line:name for manual/scripted fixing."""
from __future__ import annotations

import ast
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]

OLD_TO_NEW = {
    "instance_monitor": "ops_instance_monitor", "instance_probe": "ops_instance_probe",
    "instance_seed": "bas_instance_seed", "instance_registry": "bas_instance_registry",
    "instances_service": "bas_instance_service", "cluster_service": "bas_cluster_service",
    "machine_service": "bas_machine_service", "machine_test_service": "bas_machine_test_service",
    "machine_config_service": "cfg_machine_config_service", "voice_service": "bas_voice_service",
    "voice_precompute": "bas_voice_precompute", "config_service": "cfg_config_service",
    "draft_service": "cfg_draft_service", "front_setting_service": "cfg_front_setting_service",
    "front_setting_catalog": "cfg_front_setting_catalog", "template_service": "cfg_template_service",
    "release_service": "cfg_release_service", "param_schema_service": "cfg_param_schema_service",
    "pipeline_document_service": "pipe_document_service", "pipeline_agent_sync_service": "pipe_agent_sync_service",
    "pipeline_diff_service": "pipe_diff_service", "pipeline_validate_service": "pipe_validate_service",
    "pipeline_metrics_service": "pipe_metrics_service", "model_registry_sync_service": "mdl_registry_sync_service",
    "service_registry_service": "mdl_service_registry_service", "session_record_service": "sess_record_service",
    "callback_service": "cb_callback_service", "tool_service": "tool_definition_service",
    "lb_service": "ops_lb_service", "lb_policy_service": "ops_lb_policy_service",
    "route_log_writer": "ops_route_log_writer", "token_analytics_service": "ops_token_analytics_service",
    "turn_latency_service": "ops_turn_latency_service", "turn_latency_indexer": "ops_turn_latency_indexer",
    "agent_registry_service": "ops_agent_registry_service",
    "lb_repository": "ops_lb_repository", "model_registry_repository": "mdl_registry_repository",
    "turn_latency_repository": "ops_turn_latency_repository", "backend_metric_repository": "ops_backend_metric_repository",
    "proxy_metric_repository": "ops_proxy_metric_repository", "instance_metric_repository": "ops_instance_metric_repository",
    "instance_runtime_repository": "ops_instance_runtime_repository", "allocator_lease_repository": "ops_allocator_lease_repository",
    "machine_command_repository": "ops_machine_command_repository", "machine_config_repository": "cfg_machine_config_repository",
    "config_repository": "cfg_config_repository", "version_repository": "cfg_version_repository",
    "cluster_repository": "bas_cluster_repository", "instance_repository": "bas_instance_repository",
    "machine_repository": "bas_machine_repository", "user_repository": "bas_user_repository",
    "voice_repository": "bas_voice_repository", "audit_repository": "ops_audit_repository",
    "session_record_repository": "sess_record_repository", "callback_repository": "cb_callback_repository",
    "tool_repository": "tool_definition_repository", "template_repository": "cfg_template_repository",
    "pipeline_draft_repository": "pipe_draft_repository", "turn_event_repository": "pipe_turn_event_repository",
    "token_metric_repository": "ops_token_metric_repository", "front_setting_repository": "cfg_front_setting_repository",
}


def main() -> None:
    hits: list[str] = []
    for root in (BACKEND / "app", BACKEND / "tests"):
        for path in root.rglob("*.py"):
            try:
                tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
            except SyntaxError:
                continue
            # collect imported names
            imported: set[str] = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    for a in node.names:
                        imported.add(a.asname or a.name)
                elif isinstance(node, ast.Import):
                    for a in node.names:
                        imported.add(a.asname or a.name.split(".")[0])
            # find Name loads matching old names that are NOT imported
            for node in ast.walk(tree):
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                    if node.id in OLD_TO_NEW and node.id not in imported:
                        hits.append(f"{path.relative_to(BACKEND)}:{node.lineno}: {node.id} -> {OLD_TO_NEW[node.id]}")
    print("\n".join(hits))
    print(f"TOTAL {len(hits)} stale alias usages")


if __name__ == "__main__":
    main()
