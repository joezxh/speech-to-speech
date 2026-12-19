"""2026-11-29 schema normalization: global symbol + file renames.

Deterministic mapping applied to every .py under app/ and tests/:
  1. fully-qualified module paths (``app.models.param_instance`` …)
  2. class names (word-boundary)
  3. a controlled whitelist of public entity function names

Then files themselves are renamed. Historical alembic/versions are left
untouched (immutable migrations). Byte-preserving (CRLF stays CRLF).
"""
from __future__ import annotations

import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
APP = BACKEND / "app"
TESTS = BACKEND / "tests"

# module path segment renames, keyed by package
MODULE = {
    "models": {
        "param_cluster": "bas_cluster", "param_instance": "bas_instance",
        "machine": "bas_machine", "param_user": "bas_user", "voice": "bas_voice",
        "param_config": "cfg_config", "param_version": "cfg_version",
        "front_setting": "cfg_front_setting", "machine_config": "cfg_machine_config",
        "template": "cfg_template", "release": "cfg_release",
        "pipeline_draft": "pipe_draft", "pipeline_engine_snapshot": "pipe_engine_snapshot",
        "pipeline_turn_event": "pipe_turn_event", "model_registry": "mdl_registry",
        "service_registry": "mdl_service", "param_instance_runtime": "ops_instance_runtime",
        "param_instance_metric": "ops_instance_metric", "param_proxy_metric": "ops_proxy_metric",
        "param_allocator_lease": "ops_allocator_lease", "lb": "ops_lb",
        "machine_command": "ops_machine_command", "backend_metric": "ops_backend_metric",
        "token_metric": "ops_token_metric", "turn_latency": "ops_turn_latency",
        "param_audit": "ops_audit", "session_record": "sess_record",
        "callbacks": "cb_callback", "tool": "tool_definition",
    },
    "repositories": {
        "cluster_repository": "bas_cluster_repository",
        "instance_repository": "bas_instance_repository",
        "user_repository": "bas_user_repository",
        "voice_repository": "bas_voice_repository",
        "machine_repository": "bas_machine_repository",
        "config_repository": "cfg_config_repository",
        "version_repository": "cfg_version_repository",
        "front_setting_repository": "cfg_front_setting_repository",
        "machine_config_repository": "cfg_machine_config_repository",
        "template_repository": "cfg_template_repository",
        "pipeline_draft_repository": "pipe_draft_repository",
        "turn_event_repository": "pipe_turn_event_repository",
        "instance_metric_repository": "ops_instance_metric_repository",
        "instance_runtime_repository": "ops_instance_runtime_repository",
        "proxy_metric_repository": "ops_proxy_metric_repository",
        "allocator_lease_repository": "ops_allocator_lease_repository",
        "lb_repository": "ops_lb_repository",
        "machine_command_repository": "ops_machine_command_repository",
        "backend_metric_repository": "ops_backend_metric_repository",
        "token_metric_repository": "ops_token_metric_repository",
        "turn_latency_repository": "ops_turn_latency_repository",
        "audit_repository": "ops_audit_repository",
        "session_record_repository": "sess_record_repository",
        "callback_repository": "cb_callback_repository",
        "tool_repository": "tool_definition_repository",
        "model_registry_repository": "mdl_registry_repository",
    },
    "schemas": {
        "cluster": "bas_cluster", "instance": "bas_instance",
        "machine": "bas_machine", "voices": "bas_voice",
        "config": "cfg_config", "draft": "cfg_draft", "settings": "cfg_front_setting",
        "template": "cfg_template", "release": "cfg_release",
        "pipeline": "pipe_pipeline", "model": "mdl_model", "service": "mdl_service",
        "session": "sess_session", "session_record": "sess_record",
        "callbacks": "cb_callback", "tool": "tool_definition",
        "lb": "ops_lb", "turn_latency": "ops_turn_latency", "agent": "ops_agent",
    },
    "services": {
        "cluster_service": "bas_cluster_service", "instances_service": "bas_instance_service",
        "instance_registry": "bas_instance_registry", "instance_seed": "bas_instance_seed",
        "machine_service": "bas_machine_service", "machine_config_service": "cfg_machine_config_service",
        "machine_test_service": "bas_machine_test_service", "config_service": "cfg_config_service",
        "draft_service": "cfg_draft_service", "front_setting_service": "cfg_front_setting_service",
        "front_setting_catalog": "cfg_front_setting_catalog", "template_service": "cfg_template_service",
        "release_service": "cfg_release_service", "param_schema_service": "cfg_param_schema_service",
        "pipeline_document_service": "pipe_document_service",
        "pipeline_agent_sync_service": "pipe_agent_sync_service",
        "pipeline_diff_service": "pipe_diff_service", "pipeline_validate_service": "pipe_validate_service",
        "pipeline_metrics_service": "pipe_metrics_service",
        "model_registry_sync_service": "mdl_registry_sync_service",
        "service_registry_service": "mdl_service_registry_service",
        "session_record_service": "sess_record_service", "callback_service": "cb_callback_service",
        "tool_service": "tool_definition_service", "lb_service": "ops_lb_service",
        "lb_policy_service": "ops_lb_policy_service", "route_log_writer": "ops_route_log_writer",
        "token_analytics_service": "ops_token_analytics_service",
        "turn_latency_service": "ops_turn_latency_service", "turn_latency_indexer": "ops_turn_latency_indexer",
        "instance_monitor": "ops_instance_monitor", "instance_probe": "ops_instance_probe",
        "agent_registry_service": "ops_agent_registry_service",
        "allocator": "ops_allocator", "allocator_store": "ops_allocator_store",
        "db_allocator_store": "ops_db_allocator_store",
        "voice_service": "bas_voice_service", "voice_precompute": "bas_voice_precompute",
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
}

# class name renames (longest first to avoid prefix collisions)
CLASSES = {
    "ParamPipelineEngineSnapshot": "PipeEngineSnapshot",
    "ParamMachineWorkload": "OpsWorkload",
    "ParamAgentConfigVersion": "CfgAgentConfigVersion",
    "ParamFrontSetting": "CfgFrontSetting",
    "ParamInstanceRuntime": "OpsInstanceRuntime",
    "ParamInstanceMetric": "OpsInstanceMetric",
    "ParamAllocatorLease": "OpsAllocatorLease",
    "ParamProxyMetric": "OpsProxyMetric",
    "ParamBackendMetric": "OpsBackendMetric",
    "ParamTokenMetric": "OpsTokenMetric",
    "ParamServiceRegistry": "MdlService",
    "ParamModelDeployment": "MdlDeployment",
    "ParamModelBackend": "MdlBackend",
    "ParamModelCard": "MdlCard",
    "ParamMachineCommand": "OpsMachineCommand",
    "ParamMachineConfig": "CfgMachineValue",
    "ParamMachineDraft": "CfgMachineDraft",
    "ParamSessionRecord": "SessRecord",
    "ParamSessionMessage": "SessMessage",
    "ParamSessionClip": "SessClip",
    "ParamLbAffinity": "OpsLbAffinity",
    "ParamLbRouteLog": "OpsLbRouteLog",
    "ParamCluster": "BasCluster",
    "ParamInstance": "BasInstance",
    "ParamMachine": "BasMachine",
    "ParamConfig": "CfgConfig",
    "ParamVersion": "CfgVersion",
    "ParamTemplate": "CfgTemplate",
    "ParamRelease": "CfgRelease",
    "ParamLbRule": "OpsLbRule",
    "ParamAudit": "OpsAudit",
    "ParamUser": "BasUser",
    "PipelineDraft": "PipeDraft",
    "PipelineTurnEvent": "PipeTurnEvent",
    "TurnLatencyRow": "OpsTurnLatency",
    "CallbackDeliveryLog": "CbDeliveryLog",
    "CallbackTarget": "CbTarget",
    "ConsoleTool": "ToolDefinition",
    "CalendarEvent": "ToolCalendarEvent",
    "Voice": "BasVoice",
    # repositories
    "AllocatorLeaseRepository": "OpsAllocatorLeaseRepository",
    "InstanceRuntimeRepository": "OpsInstanceRuntimeRepository",
    "InstanceMetricRepository": "OpsInstanceMetricRepository",
    "MachineCommandRepository": "OpsMachineCommandRepository",
    "MachineConfigRepository": "CfgMachineConfigRepository",
    "FrontSettingRepository": "CfgFrontSettingRepository",
    "PipelineDraftRepository": "PipeDraftRepository",
    "ProxyMetricRepository": "OpsProxyMetricRepository",
    "SessionRecordRepository": "SessRecordRepository",
    "CallbackRepository": "CbCallbackRepository",
    "ClusterRepository": "BasClusterRepository",
    "InstanceRepository": "BasInstanceRepository",
    "MachineRepository": "BasMachineRepository",
    "ConfigRepository": "CfgConfigRepository",
    "VersionRepository": "CfgVersionRepository",
    "TemplateRepository": "CfgTemplateRepository",
    "AuditRepository": "OpsAuditRepository",
    "UserRepository": "BasUserRepository",
    "VoiceRepository": "BasVoiceRepository",
    "ToolRepository": "ToolDefinitionRepository",
    "TurnEventRepository": "PipeTurnEventRepository",
    "TokenDelta": "OpsTokenDelta", "TokenSum": "OpsTokenSum",
    # services
    "InMemoryAllocatorStore": "OpsInMemoryAllocatorStore",
    "DbAllocatorStore": "OpsDbAllocatorStore",
    "AllocatorStore": "OpsAllocatorStore",
    "InstanceRegistry": "BasInstanceRegistry",
    "CallbackServiceError": "CbCallbackServiceError",
    "RouteLogEntry": "OpsRouteLogEntry",
    "WorkloadIn": "BasWorkloadIn", "WorkloadOut": "BasWorkloadOut",
    "MachineCreate": "BasMachineCreate", "MachineUpdate": "BasMachineUpdate",
    "MachineOut": "BasMachineOut", "MachineDetail": "BasMachineDetail",
    "RegisterTestIn": "BasRegisterTestIn", "AutoRegisterIn": "BasAutoRegisterIn",
    "QueueTicket": "OpsQueueTicket", "InstanceSpec": "BasInstanceSpec",
    "RuntimeState": "BasRuntimeState",
    # schemas
    "AgentMachineIdentity": "OpsAgentMachineIdentity",
    "AgentLogBatchIn": "OpsAgentLogBatchIn", "AgentLogsIn": "OpsAgentLogsIn",
    "AgentWorkload": "OpsAgentWorkload", "AgentRegisterIn": "OpsAgentRegisterIn",
    "AgentPipelineReportIn": "OpsAgentPipelineReportIn",
    "AgentConfigReportIn": "OpsAgentConfigReportIn", "AgentConfigAckIn": "OpsAgentConfigAckIn",
    "AgentTurnLatencyIn": "OpsAgentTurnLatencyIn", "AgentCommandReportIn": "OpsAgentCommandReportIn",
    "AgentDrainIn": "OpsAgentDrainIn",
    "CallbackTargetCreate": "CbTargetCreate", "CallbackTargetUpdate": "CbTargetUpdate",
    "CallbackTargetOut": "CbTargetOut", "CallbackBatchRequest": "CbBatchRequest",
    "DeliveryLogOut": "CbDeliveryLogOut",
    "ClusterCreate": "BasClusterCreate", "ClusterUpdate": "BasClusterUpdate",
    "ConfigUpdateRequest": "CfgConfigUpdateRequest",
    "DraftPatchRequest": "CfgDraftPatchRequest", "PublishRequest": "CfgPublishRequest",
    "RollbackRequest": "CfgRollbackRequest",
    "InstanceCreate": "BasInstanceCreate", "InstanceBinding": "BasInstanceBinding",
    "HangupRequest": "BasHangupRequest",
    "LbRuleCreate": "OpsLbRuleCreate", "LbRuleUpdate": "OpsLbRuleUpdate",
    "WorkloadsPut": "BasWorkloadsPut", "MachineDraftPut": "BasMachineDraftPut",
    "MachineDeployIn": "BasMachineDeployIn", "MachineCommandIn": "OpsMachineCommandIn",
    "MachineTestIn": "BasMachineTestIn",
    "ModelManagedUpdate": "MdlManagedUpdate", "AgentModelCardsIn": "OpsAgentModelCardsIn",
    "AgentModelDeploymentsIn": "OpsAgentModelDeploymentsIn",
    "PipelineDraftPutRequest": "PipeDraftPutRequest", "PipelineValidateRequest": "PipeValidateRequest",
    "PipelineDiffRequest": "PipeDiffRequest", "PipelinePublishRequest": "PipePublishRequest",
    "PipelineMergeParamRequest": "PipeMergeParamRequest",
    "ReleaseCreate": "CfgReleaseCreate", "StageResultIn": "CfgStageResultIn",
    "ReleaseOut": "CfgReleaseOut",
    "ServiceCreate": "MdlServiceCreate", "ServiceUpdate": "MdlServiceUpdate",
    "SessionUpdateRequest": "SessUpdateRequest",
    "SessionMessageIn": "SessMessageIn", "SessionRecordSave": "SessRecordSave",
    "SessionRecordUpdate": "SessRecordUpdate", "SessionMessageUpdate": "SessMessageUpdate",
    "SessionBatchDelete": "SessBatchDelete",
    "FrontSettingsUpdate": "CfgFrontSettingsUpdate",
    "TemplateFieldIn": "CfgTemplateFieldIn", "TemplateCreate": "CfgTemplateCreate",
    "TemplateUpdate": "CfgTemplateUpdate",
    "ToolParamIn": "ToolDefinitionParamIn", "ToolCreate": "ToolDefinitionCreate",
    "ToolUpdate": "ToolDefinitionUpdate", "ToolInvoke": "ToolDefinitionInvoke",
    "TurnLatencyWindow": "OpsTurnLatencyWindow", "TurnLatencyStage": "OpsTurnLatencyStage",
    "TurnLatencyE2E": "OpsTurnLatencyE2E", "TurnLatencyHold": "OpsTurnLatencyHold",
    "TurnLatencyStages": "OpsTurnLatencyStages", "TurnLatencySummary": "OpsTurnLatencySummary",
    "TurnLatencyItem": "OpsTurnLatencyItem", "TurnLatencySource": "OpsTurnLatencySource",
    "TurnLatencyIndex": "OpsTurnLatencyIndex", "TurnLatencyPage": "OpsTurnLatencyPage",
    "VoiceDuplicateRequest": "BasVoiceDuplicateRequest",
}

# public entity function renames (word-boundary, exact tokens only)
FUNCTIONS = {
    "list_clusters": "list_bas_clusters", "get_cluster": "get_bas_cluster",
    "create_cluster": "create_bas_cluster", "update_cluster": "update_bas_cluster",
    "delete_cluster": "delete_bas_cluster", "switch_cluster": "switch_bas_cluster",
    "cluster_events": "bas_cluster_events", "exists_cluster": "exists_bas_cluster",
    "list_instances": "list_bas_instances", "get_instance": "get_bas_instance",
    "register_instance": "register_bas_instance", "remove_instance": "remove_bas_instance",
    "bind_instance_machine": "bind_bas_instance_machine",
    "list_machines": "list_bas_machines", "get_machine": "get_bas_machine",
    "create_machine": "create_bas_machine", "update_machine": "update_bas_machine",
    "delete_machine": "delete_bas_machine", "upsert_workloads": "upsert_ops_workloads",
    "list_workloads": "list_ops_workloads", "replace_workloads": "replace_ops_workloads",
    "list_voices": "list_bas_voices", "create_voice": "create_bas_voice",
    "get_voice": "get_bas_voice", "get_voice_audio": "get_bas_voice_audio",
    "duplicate_voice": "duplicate_bas_voice", "delete_voice": "delete_bas_voice",
    "list_models": "list_mdl_models", "get_backend": "get_mdl_backend",
    "update_model": "update_mdl_model", "sync_models": "sync_mdl_models",
    "list_services": "list_mdl_services", "get_service": "get_mdl_service",
    "create_service": "create_mdl_service", "update_service": "update_mdl_service",
    "delete_service": "delete_mdl_service",
    "list_templates": "list_cfg_templates", "get_template": "get_cfg_template",
    "create_template": "create_cfg_template", "update_template": "update_cfg_template",
    "delete_template": "delete_cfg_template",
    "list_tools": "list_tool_definitions", "get_tool": "get_tool_definition",
    "create_tool": "create_tool_definition", "update_tool": "update_tool_definition",
    "delete_tool": "delete_tool_definition", "copy_tool": "copy_tool_definition",
    "toggle_tool": "toggle_tool_definition", "invoke_tool": "invoke_tool_definition",
    "list_records": "list_sess_records", "get_record": "get_sess_record",
    "save_record": "save_sess_record", "update_record": "update_sess_record",
    "delete_record": "delete_sess_record", "delete_records": "delete_sess_records",
    "update_message": "update_sess_message", "delete_message": "delete_sess_message",
    "clear_messages": "clear_sess_messages", "upload_clip": "upload_sess_clip",
    "download_clip": "download_sess_clip",
    "list_targets": "list_cb_targets", "get_target": "get_cb_target",
    "create_target": "create_cb_target", "update_target": "update_cb_target",
    "delete_target": "delete_cb_target", "batch_targets": "batch_cb_targets",
    "list_rules": "list_ops_lb_rules", "create_rule": "create_ops_lb_rule",
    "update_rule": "update_ops_lb_rule", "delete_rule": "delete_ops_lb_rule",
    "merge_param_draft": "merge_pipe_draft",
}


def replace_all(text: str) -> str:
    # module paths (fully qualified, longest first)
    for pkg, mapping in MODULE.items():
        for old, new in sorted(mapping.items(), key=lambda kv: -len(kv[0])):
            text = text.replace(f"app.{pkg}.{old}", f"app.{pkg}.{new}")
    # class names
    for old, new in sorted(CLASSES.items(), key=lambda kv: -len(kv[0])):
        text = re.sub(rf"\b{re.escape(old)}\b", new, text)
    # function names
    for old, new in FUNCTIONS.items():
        text = re.sub(rf"\b{re.escape(old)}\b", new, text)
    return text


def main() -> None:
    files = [p for root in (APP, TESTS) for p in root.rglob("*.py")]
    changed = 0
    for path in files:
        if path.name == "rename_symbols.py":
            continue
        original = path.read_bytes()
        updated = replace_all(original.decode("utf-8")).encode("utf-8")
        if updated != original:
            path.write_bytes(updated)
            changed += 1
    print(f"symbol renames applied to {changed}/{len(files)} python files")

    # rename files within each package
    renamed = 0
    for pkg, mapping in MODULE.items():
        root = APP / pkg
        for old, new in mapping.items():
            src = root / f"{old}.py"
            dst = root / f"{new}.py"
            if src.exists():
                src.rename(dst)
                renamed += 1
    print(f"renamed {renamed} files")


if __name__ == "__main__":
    main()
