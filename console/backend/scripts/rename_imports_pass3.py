"""Pass 3: rename module names inside parenthesised `from X import (...)` blocks."""
from __future__ import annotations

import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
APP = BACKEND / "app"
TESTS = BACKEND / "tests"

SERVICES = {
    "instance_monitor": "ops_instance_monitor", "instance_seed": "bas_instance_seed",
    "instance_registry": "bas_instance_registry", "instance_probe": "ops_instance_probe",
    "route_log_writer": "ops_route_log_writer", "turn_latency_indexer": "ops_turn_latency_indexer",
    "agent_registry_service": "ops_agent_registry_service",
    "pipeline_document_service": "pipe_document_service",
    "pipeline_diff_service": "pipe_diff_service",
    "pipeline_validate_service": "pipe_validate_service",
    "pipeline_agent_sync_service": "pipe_agent_sync_service",
    "pipeline_metrics_service": "pipe_metrics_service",
    "model_registry_sync_service": "mdl_registry_sync_service",
    "service_registry_service": "mdl_service_registry_service",
    "machine_command_service": "machine_command_service",  # bash alias kept
    "machine_config_service": "cfg_machine_config_service",
    "config_service": "cfg_config_service", "draft_service": "cfg_draft_service",
    "voice_service": "bas_voice_service", "template_service": "cfg_template_service",
    "release_service": "cfg_release_service", "cluster_service": "bas_cluster_service",
    "instances_service": "bas_instance_service", "machine_service": "bas_machine_service",
    "session_record_service": "sess_record_service", "callback_service": "cb_callback_service",
    "tool_service": "tool_definition_service", "lb_service": "ops_lb_service",
    "lb_policy_service": "ops_lb_policy_service",
    "token_analytics_service": "ops_token_analytics_service",
    "turn_latency_service": "ops_turn_latency_service",
    "allocator": "ops_allocator", "front_setting_service": "cfg_front_setting_service",
}
ROUTERS = {
    "agent": "ops_agent", "audit": "ops_audit", "callbacks": "cb_callbacks",
    "clusters": "bas_clusters", "config": "cfg_config", "instances": "bas_instances",
    "lb": "ops_lb", "machines": "bas_machines", "models": "mdl_models",
    "pipeline": "pipe_pipeline", "profiles": "cfg_profiles", "releases": "cfg_releases",
    "services": "mdl_services", "sessions_records": "sess_records",
    "settings": "cfg_front_settings", "templates": "cfg_templates",
    "tokens": "ops_tokens", "tools": "tool_definitions", "traffic": "ops_traffic",
    "turn_latency": "ops_turn_latency", "voices": "bas_voices",
}


def fix_block(text: str, pkg: str, mapping: dict[str, str]) -> str:
    pattern = re.compile(rf"(from app\.{pkg} import \()(.*?)(\))", re.DOTALL)

    def repl(m: re.Match) -> str:
        body = m.group(2)
        for old, new in sorted(mapping.items(), key=lambda kv: -len(kv[0])):
            if old != new:
                body = re.sub(rf"(?m)^(\s*){re.escape(old)}\b", rf"\1{new}", body)
        return m.group(1) + body + m.group(3)

    return pattern.sub(repl, text)


def main() -> None:
    changed = 0
    for root in (APP, TESTS):
        for path in root.rglob("*.py"):
            if path.name.startswith("rename_"):
                continue
            original = path.read_bytes()
            text = original.decode("utf-8")
            updated = fix_block(text, "services", SERVICES)
            updated = fix_block(updated, "routers", ROUTERS)
            if updated != text:
                path.write_bytes(updated.encode("utf-8"))
                changed += 1
    print(f"pass 3 updated {changed} files")


if __name__ == "__main__":
    main()
