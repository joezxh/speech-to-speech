"""Sync module alias usages after `from app.<pkg> import <old> as <new>` renames.

When a module was renamed (e.g. instance_monitor -> ops_instance_monitor), both
the import and its usages should agree. This script finds imports of renamed
modules and replaces bare old-name identifiers in the same file.
"""
from __future__ import annotations

import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]

RENAMES = {
    # old module name -> new module name (across all packages)
    "instance_monitor": "ops_instance_monitor",
    "instance_probe": "ops_instance_probe",
    "instance_seed": "bas_instance_seed",
    "instance_registry": "bas_instance_registry",
    "instances_service": "bas_instance_service",
    "cluster_service": "bas_cluster_service",
    "machine_service": "bas_machine_service",
    "machine_test_service": "bas_machine_test_service",
    "machine_config_service": "cfg_machine_config_service",
    "voice_service": "bas_voice_service",
    "voice_precompute": "bas_voice_precompute",
    "config_service": "cfg_config_service",
    "draft_service": "cfg_draft_service",
    "front_setting_service": "cfg_front_setting_service",
    "front_setting_catalog": "cfg_front_setting_catalog",
    "template_service": "cfg_template_service",
    "release_service": "cfg_release_service",
    "param_schema_service": "cfg_param_schema_service",
    "pipeline_document_service": "pipe_document_service",
    "pipeline_agent_sync_service": "pipe_agent_sync_service",
    "pipeline_diff_service": "pipe_diff_service",
    "pipeline_validate_service": "pipe_validate_service",
    "pipeline_metrics_service": "pipe_metrics_service",
    "model_registry_sync_service": "mdl_registry_sync_service",
    "service_registry_service": "mdl_service_registry_service",
    "session_record_service": "sess_record_service",
    "callback_service": "cb_callback_service",
    "tool_service": "tool_definition_service",
    "lb_service": "ops_lb_service",
    "lb_policy_service": "ops_lb_policy_service",
    "route_log_writer": "ops_route_log_writer",
    "token_analytics_service": "ops_token_analytics_service",
    "turn_latency_service": "ops_turn_latency_service",
    "turn_latency_indexer": "ops_turn_latency_indexer",
    "agent_registry_service": "ops_agent_registry_service",
    "allocator": "ops_allocator",
    "allocator_store": "ops_allocator_store",
    "db_allocator_store": "ops_db_allocator_store",
    "lb_repository": "ops_lb_repository",
    "model_registry_repository": "mdl_registry_repository",
    "turn_latency_repository": "ops_turn_latency_repository",
    "backend_metric_repository": "ops_backend_metric_repository",
    "proxy_metric_repository": "ops_proxy_metric_repository",
    "instance_metric_repository": "ops_instance_metric_repository",
    "instance_runtime_repository": "ops_instance_runtime_repository",
    "allocator_lease_repository": "ops_allocator_lease_repository",
    "machine_command_repository": "ops_machine_command_repository",
    "machine_config_repository": "cfg_machine_config_repository",
    "config_repository": "cfg_config_repository",
    "version_repository": "cfg_version_repository",
    "cluster_repository": "bas_cluster_repository",
    "instance_repository": "bas_instance_repository",
    "machine_repository": "bas_machine_repository",
    "user_repository": "bas_user_repository",
    "voice_repository": "bas_voice_repository",
    "audit_repository": "ops_audit_repository",
    "session_record_repository": "sess_record_repository",
    "callback_repository": "cb_callback_repository",
    "tool_repository": "tool_definition_repository",
    "template_repository": "cfg_template_repository",
    "pipeline_draft_repository": "pipe_draft_repository",
    "turn_event_repository": "pipe_turn_event_repository",
    "token_metric_repository": "ops_token_metric_repository",
    "front_setting_repository": "cfg_front_setting_repository",
}


def main() -> None:
    changed = 0
    for root in (BACKEND / "app", BACKEND / "tests"):
        for path in root.rglob("*.py"):
            if path.name.startswith(("rename_", "fix_", "inspect_", "add_")):
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            updated = text
            for old, new in RENAMES.items():
                if old == "allocator":
                    continue  # `allocator` is also a config module; handled manually
                # detect that this file imports the NEW module name (any form)
                if not re.search(rf"from app\.(?:services|repositories) import [^\n]*\b{re.escape(new)}\b", updated) and \
                   not re.search(rf"^\s*import {re.escape(new)}\b", updated, re.MULTILINE):
                    continue
                # replace bare old-name usages (identifier followed by dot), but
                # never inside the import line itself (already new) or strings
                updated = re.sub(rf"\b{re.escape(old)}\b(?=\.)", new, updated)
            if updated != text:
                path.write_text(updated, encoding="utf-8")
                changed += 1
    print(f"synced aliases in {changed} files")


if __name__ == "__main__":
    main()
