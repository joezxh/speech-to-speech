
===== MODELS =====
app/models/backend_metric.py :: class:ParamBackendMetric
app/models/callbacks.py :: class:CallbackTarget, class:CallbackDeliveryLog
app/models/comments.py :: def:_literal, def:apply_comments, def:comment_statements, def:drop_comment_statements, def:_statements
app/models/front_setting.py :: class:ParamFrontSetting
app/models/lb.py :: class:ParamLbRule, class:ParamLbAffinity, class:ParamLbRouteLog
app/models/machine.py :: class:ParamMachine, class:ParamMachineWorkload
app/models/machine_command.py :: class:ParamMachineCommand
app/models/machine_config.py :: class:ParamMachineConfig, class:ParamMachineDraft, class:ParamAgentConfigVersion
app/models/model_registry.py :: class:ParamModelBackend, class:ParamModelCard, class:ParamModelReport
app/models/param_allocator_lease.py :: class:ParamAllocatorLease
app/models/param_audit.py :: class:ParamAudit
app/models/param_cluster.py :: class:ParamCluster
app/models/param_config.py :: class:ParamConfig
app/models/param_draft.py :: class:ParamDraft
app/models/param_instance.py :: class:ParamInstance
app/models/param_instance_metric.py :: class:ParamInstanceMetric
app/models/param_instance_runtime.py :: class:ParamInstanceRuntime
app/models/param_proxy_metric.py :: class:ParamProxyMetric
app/models/param_user.py :: class:ParamUser
app/models/param_version.py :: class:ParamVersion
app/models/pipeline_draft.py :: class:PipelineDraft
app/models/pipeline_engine_snapshot.py :: class:ParamPipelineEngineSnapshot
app/models/pipeline_turn_event.py :: class:PipelineTurnEvent
app/models/release.py :: class:ParamRelease
app/models/service_registry.py :: class:ParamServiceRegistry, class:ParamModelDeployment
app/models/session_record.py :: class:ParamSessionRecord, class:ParamSessionMessage, class:ParamSessionClip
app/models/template.py :: class:ParamTemplate
app/models/token_metric.py :: class:ParamTokenMetric
app/models/tool.py :: class:ConsoleTool, class:CalendarEvent
app/models/turn_latency.py :: class:TurnLatencyRow
app/models/voice.py :: class:Voice

===== REPOSITORIES =====
app/repositories/allocator_lease_repository.py :: class:AllocatorLeaseRepository
app/repositories/audit_repository.py :: class:AuditRepository
app/repositories/backend_metric_repository.py :: def:_clamp, def:append_backend_deltas, def:_range, def:_window_filter, def:by_kind, def:by_model, def:by_machine, def:trend
app/repositories/callback_repository.py :: class:CallbackRepository
app/repositories/cluster_repository.py :: class:ClusterRepository
app/repositories/config_repository.py :: class:ConfigRepository
app/repositories/draft_repository.py :: class:DraftRepository
app/repositories/front_setting_repository.py :: class:FrontSettingRepository
app/repositories/instance_metric_repository.py :: def:_as_aware, class:InstanceMetricRepository
app/repositories/instance_repository.py :: class:InstanceRepository
app/repositories/instance_runtime_repository.py :: class:InstanceRuntimeRepository
app/repositories/lb_repository.py :: def:rules_ordered, def:append_route_log, def:route_logs_since, def:put_affinity, def:get_affinity
app/repositories/machine_command_repository.py :: class:MachineCommandRepository
app/repositories/machine_config_repository.py :: class:MachineConfigRepository
app/repositories/machine_repository.py :: class:MachineRepository
app/repositories/model_registry_repository.py :: def:_tags, def:_card_out, def:list_cards, def:get_card, def:upsert_card, def:set_managed, def:card_json, def:list_backends, def:get_backend, def:upsert_backend, def:backend_json
app/repositories/pipeline_draft_repository.py :: class:PipelineDraftRepository
app/repositories/proxy_metric_repository.py :: def:_as_aware, class:ProxyMetricRepository
app/repositories/session_record_repository.py :: class:SessionRecordRepository
app/repositories/template_repository.py :: class:TemplateRepository
app/repositories/token_metric_repository.py :: class:TokenDelta, class:TokenSum, def:_clamp, def:append_delta, def:window_sum
app/repositories/tool_repository.py :: class:ToolRepository
app/repositories/turn_event_repository.py :: class:TurnEventRepository, def:encode_cursor, def:decode_cursor, def:row_to_frame_dict
app/repositories/turn_latency_repository.py :: def:build_upsert, def:upsert_many, def:rebuild_many, def:to_ms, def:percentile, def:fetch, def:count_in_window, def:latest_ingested_at, def:prune
app/repositories/user_repository.py :: class:UserRepository
app/repositories/version_repository.py :: def:_sha, class:VersionRepository
app/repositories/voice_repository.py :: class:VoiceRepository

===== SCHEMAS =====
app/schemas/agent.py :: class:AgentMachineIdentity, class:AgentLogBatchIn, class:AgentLogsIn, class:AgentWorkload, class:AgentRegisterIn, class:HeartbeatIn, class:AgentPipelineReportIn, class:AgentConfigReportIn, class:AgentConfigAckIn, class:AgentTurnLatencyIn, class:AgentCommandReportIn, class:AgentDrainIn
app/schemas/auth.py :: class:LoginRequest, class:RefreshRequest
app/schemas/callbacks.py :: class:CallbackTargetCreate, class:CallbackTargetUpdate, class:CallbackTargetOut, class:CallbackBatchRequest, class:TestDeliveryResult, class:DeliveryLogOut
app/schemas/cluster.py :: class:ClusterCreate, class:ClusterUpdate
app/schemas/common.py :: class:ApiResponse, def:ok, def:iso_utc, def:json_safe, class:PageData
app/schemas/config.py :: class:ConfigUpdateRequest
app/schemas/draft.py :: class:DraftPatchRequest, class:PublishRequest, class:RollbackRequest
app/schemas/instance.py :: class:HangupRequest, class:InstanceCreate, class:InstanceBinding, def:metric_point, def:proxy_metric_point
app/schemas/lb.py :: class:LbRuleCreate, class:LbRuleUpdate
app/schemas/logs.py :: class:LogLine, class:LogSource, class:LogScanned, class:LogPage, class:AnalyzeRequest, class:SentStats, class:ErrorRow, class:CriticalRow, class:RootCauseRow, class:ActionRow, class:LogAnalysisResult, class:AnalyzeResponse
app/schemas/machine.py :: class:WorkloadsPut, class:MachineDraftPut, class:MachineDeployIn, class:MachineCommandIn, class:MachineTestIn
app/schemas/model.py :: class:ModelManagedUpdate, class:AgentModelCardsIn, class:AgentModelDeploymentsIn
app/schemas/pipeline.py :: class:PipelineDraftPutRequest, class:PipelineValidateRequest, class:PipelineDiffRequest, class:PipelinePublishRequest, class:PipelineMergeParamRequest
app/schemas/release.py :: class:ReleaseCreate, class:StageResultIn, class:ReleaseOut
app/schemas/service.py :: class:ServiceCreate, class:ServiceUpdate
app/schemas/session.py :: class:SessionUpdateRequest
app/schemas/session_record.py :: class:SessionMessageIn, class:SessionRecordSave, class:SessionRecordUpdate, class:SessionMessageUpdate, class:SessionBatchDelete
app/schemas/settings.py :: class:FrontSettingsUpdate
app/schemas/smart_settings.py :: class:SmartFetchIn, class:SmartAnalyzeIn
app/schemas/template.py :: class:TemplateFieldIn, class:TemplateCreate, class:TemplateUpdate
app/schemas/tool.py :: class:ToolParamIn, class:ToolCreate, class:ToolUpdate, class:ToolInvoke
app/schemas/turn_latency.py :: class:TurnLatencyWindow, class:TurnLatencyStage, class:TurnLatencyE2E, class:TurnLatencyHold, class:TurnLatencyStages, class:TurnLatencySummary, class:TurnLatencyItem, class:TurnLatencySource, class:TurnLatencyIndex, class:TurnLatencyPage
app/schemas/voices.py :: class:VoiceDuplicateRequest

===== SERVICES =====
app/services/agent_config_service.py :: def:secret_keys_filtered, def:_etag, def:_baseline_profile, def:_resolve_profile, def:_machine_row, def:_coerce_draft, def:peek_version, def:render_target, def:_prune_old_versions, def:latest_snapshot, def:pull, def:_expected_values, def:_values_equal, def:report_values, def:ack
app/services/agent_latency_service.py :: def:report_rows
app/services/agent_registry_service.py :: def:caps_for, def:_host_port_of_public_addr, def:_host_port_of_base_url, def:bind_instances_by_public_addr, def:get_token_diff, def:authenticate, def:register, def:_source_value, def:apply_machine_resources, def:heartbeat
app/services/allocator.py :: def:_build_store, def:_candidates, async def:allocate, def:drain_counters, def:pending_count, async def:expire_task
app/services/allocator_store.py :: class:AllocatorStore, class:InstanceSpec, class:QueueTicket, class:InMemoryAllocatorStore
app/services/asset_service.py :: def:vendor_dir, def:agents_sdk_path, def:vad_path, def:_require
app/services/audio_proxy_service.py :: def:_client, def:_error, def:_timeout_for, def:_upstream_url, async def:forward
app/services/auth_service.py :: def:hash_password, def:verify_password, class:LoginThrottle
app/services/bootstrap_service.py :: def:ensure_default_admin
app/services/callback_service.py :: def:mask_token, class:CallbackServiceError, def:_validate_protocol, def:_fields, def:_to_out, def:list_targets, def:dispatch_configs, def:get_target, def:create_target, def:update_target, def:delete_target, def:batch_targets, def:send_test_event, def:list_logs
app/services/calls_service.py :: def:handshake_url, def:loopback_url, async def:_http, def:handshake_url_for, def:is_full_response, def:_to_response, async def:forward_selected, async def:forward
app/services/capability_probe.py :: class:CapabilityReport, async def:_status, async def:probe_capabilities, async def:_probe_realtime, async def:_probe_voiceprint, async def:_probe_emotion, async def:probe_all_capabilities
app/services/catalog_service.py :: class:CatalogError, class:Entry, class:Catalog, def:load, def:default_path, def:_read, def:_entry
app/services/cluster_service.py :: def:_validate_fields, def:list_clusters, def:get_cluster, def:exists, def:create_cluster, def:update_cluster, def:delete_cluster, def:instance_host_stats
app/services/command_waiter.py :: class:CommandWaiter
app/services/config_service.py :: class:ConfigError, def:snapshot, def:schema, def:update, def:source_summary, def:db_ok
app/services/db_allocator_store.py :: def:_default_session_factory, class:DbAllocatorStore
app/services/demo_config_service.py :: def:ice_servers, def:config
app/services/draft_service.py :: def:_iso, def:read_draft, def:save_draft, def:discard_draft
app/services/front_setting_catalog.py :: class:FrontField, def:_build, def:defaults, def:field_out
app/services/front_setting_service.py :: class:FrontSettingError, def:_coerce, def:_cast_back, def:read_front, def:update_front, def:reset_front
app/services/hot_update_service.py :: def:prune, def:hot_whitelisted, def:_walk, def:_paths, def:update, def:_target_machines, def:_forward, def:_audit
app/services/identity_service.py :: def:attach, def:_field, def:current_oauth, def:_oauth_token_expired, def:_oauth_token, def:oauth_login_required_reason, def:current_access_token, def:_user_org_names, def:_whoami_via_token, def:_orgs_via_token, def:_org_names, def:_unlimited_orgs, def:resolve_tier, def:user_view, def:_client_ip, def:resolve_identity, def:set_anon_cookie
app/services/instance_monitor.py :: def:reset_for_tests, def:refresh_specs, def:_write_runtime, def:_write_metric, def:probe_all, def:apply_capabilities, async def:probe_capabilities_round, def:sample_metrics, def:_flush_proxy_metrics, def:_counters_for, def:prune_metrics, def:_invalidate_cache, def:invalidate, def:snapshot, async def:run_forever
app/services/instance_probe.py :: class:PoolProbe, def:probe_pool, def:probe_usage, def:hangup_call
app/services/instance_registry.py :: class:RuntimeState, class:InstanceRegistry
app/services/instance_seed.py :: def:load_seed, def:apply_seed
app/services/instances_service.py :: def:host_of, def:derive_machine_counts, def:_alloc_window, def:_error_fields, def:collect, def:_container_block, def:_collect_legacy, def:_collect_registry
app/services/layout_service.py :: def:locate, def:block_for, def:read, def:read_values, def:stage_backends, def:apply, def:_assign, def:_discard, def:prune
app/services/lb_policy_service.py :: def:_rule_out, def:policy_snapshot, def:rules, def:_validate, def:_priority_free, def:create_rule, def:update_rule, def:delete_rule, def:route_stats
app/services/lb_service.py :: def:base_url, def:enabled, def:tracked_for, async def:_http, def:headers, def:login_required, def:spent, def:log_failure, def:safe_json, async def:body_field, async def:finalize, async def:start, async def:poll, async def:leave
app/services/log_analysis_service.py :: class:WindowTooLarge, class:AnalysisBusy, class:AnalysisRateLimited, class:AnalysisTimeout, class:AnalysisUnavailable, class:LogLineStub, def:_parse_ts, def:validate_window, def:redact, def:_cap, def:_template, def:_format, def:_fold, def:_header, def:prepare, def:validate_result, class:RateLimiter, def:_exclusive, def:_value, def:_loopback_url, def:_load_lines, def:_strip_fence, def:_call_loopback, def:_audit, def:analyze
app/services/log_service.py :: def:append_agent_logs, class:LogsUnavailable, def:_encode_cursor, def:_decode_cursor, def:_parse_ts, def:_iso, def:_window, def:_line_timestamp, def:_level, def:_selected, def:_read_from, def:_iter_lines, def:_sources, def:read, def:partial
app/services/machine_command_service.py :: def:_validate_reload_payload, def:_aware, def:_as_dict, def:_audit, def:issue, def:expire_stale, def:poll, def:report, def:list_for_machine
app/services/machine_config_service.py :: def:_catalog_entry, def:_machine_profile, def:_locate_live, def:expected_value, def:config_view, def:draft_values, def:drift, def:_validate_patch, def:_draft_version, def:put_draft, def:get_draft, def:clear_draft, def:deploy
app/services/machine_service.py :: def:infer_platform, def:_resolve_platform, def:hash_secret, class:WorkloadIn, class:WorkloadOut, class:MachineCreate, class:RegisterTestIn, class:AutoRegisterIn, class:MachineUpdate, class:MachineOut, class:MachineDetail, def:_workload_out, def:_detail_context, def:_machine_out, def:_audit, def:_get_row, def:list_machines, def:get_machine, def:create_machine, def:update_machine, def:delete_machine, def:upsert_workloads, def:_issue_register_code, def:registration_state, def:register_test, def:auto_register
app/services/machine_test_service.py :: def:workload_patches, def:apply_diagnostics, def:diagnostic_detail, def:build_steps, async def:run_test
app/services/metering_service.py :: def:budget_for, def:hash_key, def:sign_cookie, def:verify_cookie, def:init, def:_connect, def:_session, def:_today, def:_spent, def:_spent_max, def:_add, def:remaining, def:begin, def:heartbeat, def:end, def:sweep, def:session_live, def:take_search, def:_reconcile
app/services/model_registry_sync_service.py :: def:merge_from_reports, def:handle_agent_cards, def:handle_agent_deployments, def:sync_all
app/services/param_schema_service.py :: def:_schemas, def:all_param_keys, def:resolve_schema, def:_catalog_entry, def:_find_definition, def:default_for_key, def:validate_param
app/services/pipeline_agent_sync_service.py :: def:_machine_id_for_instance, def:handle_report, def:digest_matches, def:on_heartbeat, def:_wait, def:request_inspect, def:run_engine_validate
app/services/pipeline_diff_service.py :: def:diff, def:_resolve, def:hot_paths, def:_call_diff, def:_as_dict, def:_parse_yaml
app/services/pipeline_document_service.py :: def:base_document, def:base_version, def:read_or_init, def:normalize_document, def:upgrade_preview, def:_call_lift, def:_change_to_dict, def:_parse_yaml, def:_config_path, def:merge_param_draft, def:_apply_patch
app/services/pipeline_metrics_service.py :: def:_default_base_url, async def:_default_stream_opener, class:_InstanceFeed, class:PipelineMetricsHub, def:get_hub, def:set_hub_for_testing
app/services/pipeline_validate_service.py :: def:current_mode, def:validate, def:_engine_reachable, def:_probe_engine, def:_validate_via_engine, def:_validate_in_process, def:_call_introspection, def:_validate_structural, def:_diag, def:get_catalog, def:get_graph, def:get_graph_for_instance, def:_build_catalog_in_process, def:_proxy_get, def:_json
app/services/pool.py :: class:PoolState, class:HealthResult, def:pool_url, def:read_pool, def:read_usage, def:wait_healthy, def:_judge
app/services/process_probe.py :: class:ProcessInfo, class:ProcessProbe, class:NullProbe, def:get_probe, def:set_probe, class:SupervisorProbe, def:_build
app/services/proxy_counters.py :: def:bump, def:drain, def:reset
app/services/publish_flow_service.py :: class:Rendered, def:profile_path, def:env_path, def:require_profile, def:entries, def:live_version, def:render, def:validation_code, def:expected_size, def:_float_env, def:vram_budget, def:health_timeout, def:_exclusive, def:_finish, def:_audit, def:publish, def:publish_document, def:rollback, def:_deploy, def:_revert, def:recover_pending, def:_sha, def:_backup_path, def:backup, def:restore, def:_write, class:_Snapshot, def:_backup, def:_undo, def:_restore_env, def:_tail_logs
app/services/realtime_ticket.py :: class:TicketIdentity, def:issue, def:consume
app/services/release_service.py :: def:_out, def:_get, def:profile_rollback, def:create_release, def:advance, def:stage_result, def:rollback, def:summary
app/services/renderer_service.py :: class:_Dumper, def:_represent_dict, def:load_base, def:split_patches, def:render_yaml, def:dump_yaml, def:render_env, def:_env_value, def:parse_env, def:diff_values
app/services/restart_runner.py :: def:restart, def:wait_running
app/services/route_log_writer.py :: class:RouteLogEntry, def:submit, def:flush, def:queue_stats, def:reset_for_test
app/services/routing_service.py :: class:SessionContext, class:CandidateSpec, class:RoutingDecision, def:context_from_ticket, def:drop_sticky, def:remember_sticky_async, def:sticky_key, def:_match, class:RoutingEngine, def:_expired
app/services/runtime_service.py :: def:invalidate, def:collect, def:_degraded, async def:_collect_async, def:_build, def:_stage, def:_loaded, def:_vram, def:_busy, def:_first_byte, def:_latency, def:_window_reason, def:_alerts, def:_empty, def:_gpu, def:_metrics_tail, def:_pool, def:_pipeline_running, def:_records, def:_stamp_of, def:_stamp, def:_backend, def:_text, def:_number, def:_percentile
app/services/search_service.py :: async def:_post, async def:gate, def:_message, async def:run
app/services/seed_service.py :: def:_load, def:_service_tags, def:apply_seeds
app/services/service_registry_service.py :: def:_json, def:list_services, def:get_service, def:create_service, def:update_service, def:delete_service
app/services/session_record_service.py :: def:_check_enum, def:_audit, def:_out, def:_clip_out, def:get_row, def:list_records, def:instances, def:stats, def:list_route_logs, def:get_record, def:save_record, def:update_record, def:delete_record, def:delete_records, def:update_message, def:delete_message, def:clear_messages, def:save_clip, def:clip_bytes, def:_parse_range, def:_parse_date
app/services/smart_settings_service.py :: def:_machine_summary, def:machine_config_service_machine, def:_recent_logs, def:fetch, def:_cap_logs, def:_prompt, def:_validate_result, def:_call_llm, def:_rule_recommendations, def:analyze
app/services/status_service.py :: def:_db_ok, def:_pipeline_ok, def:snapshot
app/services/supervisor_client.py :: class:SupervisorError, class:_UnixHTTPConnection, class:_UnixTransport, def:program, def:_proxy, def:_call, def:available, def:state, def:restart
app/services/template_service.py :: def:_catalog_entries, def:normalize_fields, def:_check_enum, def:_check_scene, def:_audit, def:_out, def:get_row, def:list_templates, def:get_template, def:create_template, def:update_template, def:delete_template
app/services/token_analytics_service.py :: def:_range, def:_alloc_ok_total, def:summary, def:_env_float, def:_cost, def:trend, def:distribution, def:egress, def:policy
app/services/tool_execution_service.py :: def:_validate_url, async def:execute
app/services/tool_providers/calendar.py :: def:_out, def:calendar_list, def:calendar_create, def:calendar_delete
app/services/tool_providers/kb.py :: def:_chunks, def:kb_search
app/services/tool_providers/search.py :: def:_api_keys, def:_demo, async def:_call_anspire, async def:_call_bocha, async def:_call_serper, async def:_call_you, async def:_call_tavily, async def:search
app/services/tool_providers/weather.py :: def:_api_key, async def:weather
app/services/tool_service.py :: def:_check_enum, def:_audit, def:_out, def:_visible, def:list_tools, def:get_tool, def:create_tool, def:_writable, def:update_tool, def:delete_tool, def:copy_tool, def:toggle_tool
app/services/traffic_latency_service.py :: def:percentile, def:_range, def:latency_stats
app/services/turn_latency_indexer.py :: def:_parse_ts, def:parse_line, def:_cursor_path, def:_read_cursor, def:_write_cursor, def:_split, def:agent_channel_active, def:ingest_once, def:_tick, async def:run_forever
app/services/turn_latency_service.py :: def:_parse_ts, def:resolve_window, def:_stage, def:_values, def:summarise, def:summary_reason, def:_sources, def:_index, def:_item, def:read, def:_ms, def:prompt_block
app/services/upstream_resolver.py :: class:Allocation, def:grant_connect_url, def:inflight_enter, def:inflight_exit, def:inflight_count, def:reset_inflight, def:_has_capability, def:_healthy, def:_pick, def:_allows_routing, def:rank_session, def:rank_stateless
app/services/validator_service.py :: def:_runtime, def:_ensure_runtime_importable, def:mode, def:is_env_ref, def:validate, def:_merge_errors, def:check_values, def:_check_structure, def:_run_runtime, def:_parse_error, def:_check_vram
app/services/voice_precompute.py :: def:semaphore, def:_stage, def:progress, async def:run, def:_main
app/services/voice_service.py :: def:bindings, def:conflicts, def:_marker, def:count_references, def:references, def:voice_dir, def:audio_path, def:validate_wav, def:_write_private, def:_trim, def:ggml_configured, def:needs_precompute, def:create, def:mark_precomputing, def:mark_ready, def:mark_failed, def:used_by, def:row_payload, def:list_payload, def:get_or_404, def:duplicate, def:remove, def:backends, def:reference_marker, def:voice_ids_in

===== ROUTERS =====
app/routers/agent.py :: def:_machine_id, def:register, def:heartbeat, def:pull_config, def:report_config, def:ack_config, def:report_pipeline, def:report_model_cards, def:report_model_deployments, def:pull_commands, def:report_command, def:_bound_instances, def:agent_set_drain, def:agent_probe_instances, def:agent_upload_logs, def:report_turn_latency
app/routers/audio_proxy.py :: async def:transcriptions, async def:speech, async def:embeddings, async def:embeddings_capability, async def:emotion, async def:emotion_health
app/routers/audit.py :: def:_category, def:_parse_date, def:query_audit, def:export_audit
app/routers/auth.py :: def:_client_ip, def:_token_bundle, def:login, def:refresh, def:me
app/routers/callbacks.py :: def:list_targets, def:dispatch_config, def:create_target, def:get_target, def:update_target, def:delete_target, def:batch_targets, def:test_target, def:list_logs
app/routers/catalog.py :: def:get_catalog
app/routers/clusters.py :: def:_request_id, def:_audited, def:_row_payload, def:list_clusters, def:cluster_events, def:get_one_cluster, def:create_cluster, def:update_cluster, def:delete_cluster, def:switch_cluster
app/routers/config.py :: def:_request_id, def:get_config, def:get_config_schema, def:update_config
app/routers/demo/calls.py :: async def:calls
app/routers/demo/config.py :: def:get_config
app/routers/demo/me.py :: def:get_me
app/routers/demo/queue.py :: async def:status, async def:leave, async def:end
app/routers/demo/search.py :: class:SearchRequest, async def:search
app/routers/demo/session.py :: def:_local_mode_on, def:_dedupe_key, async def:session, async def:heartbeat, async def:end
app/routers/health.py :: def:_package_version, async def:health
app/routers/instances.py :: def:get_instances, def:bind_instance_machine, def:_registry_row, def:_request_id, def:_audit, def:register_instance, def:remove_instance, def:drain, def:undrain, def:probe, def:detail, def:metrics, def:hangup
app/routers/lb.py :: def:policy, def:list_rules, def:create_rule, def:update_rule, def:delete_rule, def:route_stats
app/routers/live_transcripts.py :: async def:stream_live_transcripts
app/routers/logs.py :: def:_iso, def:_parse_limit, async def:list_logs, def:analyze_logs
app/routers/machines.py :: def:_command_out, def:list_machines, def:get_machine, def:create_machine, def:update_machine, def:delete_machine, def:list_workloads, def:replace_workloads, def:config_view, def:drift_view, def:get_draft, def:put_draft, def:clear_draft, def:deploy_config, def:issue_command, def:list_commands, def:register_test, async def:test_machine, def:auto_register
app/routers/models.py :: def:list_models, def:get_backend, def:update_model, def:sync_models
app/routers/pipeline.py :: def:_request_id, def:_sse_payload, def:get_catalog, async def:pipeline_events, def:get_instance_graph, def:pipeline_events_archive, def:replay_step, def:merge_param_draft, def:get_pipeline_draft, def:put_pipeline_draft, def:discard_pipeline_draft, def:validate_pipeline, def:diff_pipeline, def:upgrade_preview, def:publish_pipeline, def:get_graph
app/routers/profiles.py :: def:_request_id, def:get_draft, def:post_draft, def:delete_draft, def:post_publish, def:post_rollback, def:_since, def:get_versions, def:get_audit
app/routers/realtime.py :: def:issue_realtime_ticket, def:routing_for_websocket, def:_routing_decision_for_ws, def:_drop_sticky_for_ws, def:_upstream_url, def:_upstream_ws_url, def:_subprotocols, def:_frame_field, def:_is_session_limit_error, def:_is_session_created, async def:_close_quietly, async def:_client_to_upstream, async def:_upstream_to_client, async def:_pump, async def:realtime, async def:_proxy_to_loopback, async def:_proxy_with_failover, async def:realtime_calls
app/routers/releases.py :: def:create_release, def:advance, def:stage_result, def:rollback, def:list_releases, def:summary
app/routers/runtime.py :: def:runtime_models
app/routers/services.py :: def:list_services, def:get_service, def:create_service, def:update_service, def:delete_service
app/routers/sessions.py :: def:post_session_update
app/routers/sessions_records.py :: def:list_records, def:stats, def:route_logs, def:instances, def:get_record, def:save_record, def:update_record, def:delete_record, def:delete_records, def:update_message, def:delete_message, def:clear_messages, def:upload_clip, def:download_clip
app/routers/settings.py :: def:get_front, def:put_front, def:reset_front
app/routers/smart_settings.py :: def:fetch, def:analyze
app/routers/status.py :: def:get_status
app/routers/templates.py :: def:list_templates, def:get_template, def:create_template, def:update_template, def:delete_template
app/routers/tokens.py :: def:summary, def:trend, def:distribution, def:egress, def:policy, def:backends
app/routers/tools.py :: def:list_tools, def:get_tool, def:create_tool, def:update_tool, def:delete_tool, def:copy_tool, def:toggle_tool, async def:invoke_tool
app/routers/traffic.py :: def:latency_stats, def:get_traffic_settings
app/routers/turn_latency.py :: def:_parse_limit, async def:read_turn_latency
app/routers/voices.py :: async def:_precompute, def:list_backends, def:list_voices, async def:create_voice, def:get_voice, def:get_voice_audio, def:duplicate_voice, def:delete_voice