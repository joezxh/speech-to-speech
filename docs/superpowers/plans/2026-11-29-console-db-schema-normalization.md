# 控制台数据库规范化：模块前缀 + 全量外键 + 同义表合并

日期：2026-11-29
范围：`console/backend`（42 张 ORM 表 → 合并后 40 张）
决策：A 全量重命名 / D 合并两组同义表 / B 全部加 FK + 迁移前清理孤儿
补充（用户追加）：重命名不止于表名——`app/models`、`app/repositories`、
`app/services`、`app/routers` 下的**文件名、类名、函数名**均按模块前缀同步改名。

## 0. 代码符号重命名映射（文件 / 类 / 函数）

命名规则：类名去掉 `Param`/`Pipeline` 冗余前缀，换成模块语义前缀
（`Bas`/`Cfg`/`Pipe`/`Mdl`/`Ops`/`Sess`/`Cb`/`Tool`）；文件名与之一一对应；
函数名中的实体词随之替换（如 `get_instance` → `get_bas_instance`）。

### 0.1 models 文件与类
| 旧文件 | 新文件 | 旧类 → 新类 |
|---|---|---|
| `param_cluster.py` | `bas_cluster.py` | `ParamCluster` → `BasCluster` |
| `param_instance.py` | `bas_instance.py` | `ParamInstance` → `BasInstance` |
| `machine.py` | `bas_machine.py` | `ParamMachine` → `BasMachine`；`ParamMachineWorkload` → `OpsWorkload` |
| `param_user.py` | `bas_user.py` | `ParamUser` → `BasUser` |
| `voice.py` | `bas_voice.py` | `Voice` → `BasVoice` |
| `param_config.py` | `cfg_config.py` | `ParamConfig` → `CfgConfig` |
| `param_version.py` | `cfg_version.py` | `ParamVersion` → `CfgVersion` |
| `param_draft.py` | **删除**（并入 `pipe_draft.py`） | `ParamDraft` → 删除 |
| `front_setting.py` | `cfg_front_setting.py` | `ParamFrontSetting` → `CfgFrontSetting` |
| `machine_config.py` | `cfg_machine_config.py` | `ParamMachineConfig` → `CfgMachineValue`；`ParamMachineDraft` → `CfgMachineDraft`；`ParamAgentConfigVersion` → `CfgAgentConfigVersion` |
| `template.py` | `cfg_template.py` | `ParamTemplate` → `CfgTemplate` |
| `release.py` | `cfg_release.py` | `ParamRelease` → `CfgRelease` |
| `pipeline_draft.py` | `pipe_draft.py` | `PipelineDraft` → `PipeDraft` |
| `pipeline_engine_snapshot.py` | `pipe_engine_snapshot.py` | `ParamPipelineEngineSnapshot` → `PipeEngineSnapshot` |
| `pipeline_turn_event.py` | `pipe_turn_event.py` | `PipelineTurnEvent` → `PipeTurnEvent` |
| `model_registry.py` | `mdl_registry.py` | `ParamModelBackend` → `MdlBackend`；`ParamModelCard` → `MdlCard`；`ParamModelReport` → 删除（并入快照） |
| `service_registry.py` | `mdl_service.py` | `ParamServiceRegistry` → `MdlService`；`ParamModelDeployment` → `MdlDeployment` |
| `param_instance_runtime.py` | `ops_instance_runtime.py` | `ParamInstanceRuntime` → `OpsInstanceRuntime` |
| `param_instance_metric.py` | `ops_instance_metric.py` | `ParamInstanceMetric` → `OpsInstanceMetric` |
| `param_proxy_metric.py` | `ops_proxy_metric.py` | `ParamProxyMetric` → `OpsProxyMetric` |
| `param_allocator_lease.py` | `ops_allocator_lease.py` | `ParamAllocatorLease` → `OpsAllocatorLease` |
| `lb.py` | `ops_lb.py` | `ParamLbRule` → `OpsLbRule`；`ParamLbAffinity` → `OpsLbAffinity`；`ParamLbRouteLog` → `OpsLbRouteLog` |
| `machine_command.py` | `ops_machine_command.py` | `ParamMachineCommand` → `OpsMachineCommand` |
| `backend_metric.py` | `ops_backend_metric.py` | `ParamBackendMetric` → `OpsBackendMetric` |
| `token_metric.py` | `ops_token_metric.py` | `ParamTokenMetric` → `OpsTokenMetric` |
| `turn_latency.py` | `ops_turn_latency.py` | `TurnLatencyRow` → `OpsTurnLatency` |
| `param_audit.py` | `ops_audit.py` | `ParamAudit` → `OpsAudit` |
| `session_record.py` | `sess_record.py` | `ParamSessionRecord` → `SessRecord`；`ParamSessionMessage` → `SessMessage`；`ParamSessionClip` → `SessClip` |
| `callbacks.py` | `cb_callback.py` | `CallbackTarget` → `CbTarget`；`CallbackDeliveryLog` → `CbDeliveryLog` |
| `tool.py` | `tool_definition.py` | `ConsoleTool` → `ToolDefinition`；`CalendarEvent` → `ToolCalendarEvent` |
| `comments.py` | `comments.py`（保留） | `apply_comments` 等保留 |

### 0.2 repositories 文件与类
| 旧文件 | 新文件 | 旧类 → 新类 |
|---|---|---|
| `cluster_repository.py` | `bas_cluster_repository.py` | `ClusterRepository` → `BasClusterRepository` |
| `instance_repository.py` | `bas_instance_repository.py` | `InstanceRepository` → `BasInstanceRepository` |
| `user_repository.py` | `bas_user_repository.py` | `UserRepository` → `BasUserRepository` |
| `voice_repository.py` | `bas_voice_repository.py` | `VoiceRepository` → `BasVoiceRepository` |
| `machine_repository.py` | `bas_machine_repository.py` | `MachineRepository` → `BasMachineRepository` |
| `config_repository.py` | `cfg_config_repository.py` | `ConfigRepository` → `CfgConfigRepository` |
| `version_repository.py` | `cfg_version_repository.py` | `VersionRepository` → `CfgVersionRepository` |
| `draft_repository.py` | **删除**（合并进 `pipe_draft_repository.py`） | `DraftRepository` → 并入 `PipeDraftRepository` |
| `audit_repository.py` | `ops_audit_repository.py` | `AuditRepository` → `OpsAuditRepository` |
| `front_setting_repository.py` | `cfg_front_setting_repository.py` | `FrontSettingRepository` → `CfgFrontSettingRepository` |
| `machine_config_repository.py` | `cfg_machine_config_repository.py` | `MachineConfigRepository` → `CfgMachineConfigRepository` |
| `template_repository.py` | `cfg_template_repository.py` | `TemplateRepository` → `CfgTemplateRepository` |
| `pipeline_draft_repository.py` | `pipe_draft_repository.py` | `PipelineDraftRepository` → `PipeDraftRepository` |
| `turn_event_repository.py` | `pipe_turn_event_repository.py` | `TurnEventRepository` → `PipeTurnEventRepository` |
| `model_registry_repository.py` | `mdl_registry_repository.py` | （模块级函数保留） |
| `service_registry_repository.py`（无此文件，service 直连） | — | — |
| `instance_metric_repository.py` | `ops_instance_metric_repository.py` | `InstanceMetricRepository` → `OpsInstanceMetricRepository` |
| `instance_runtime_repository.py` | `ops_instance_runtime_repository.py` | `InstanceRuntimeRepository` → `OpsInstanceRuntimeRepository` |
| `proxy_metric_repository.py` | `ops_proxy_metric_repository.py` | `ProxyMetricRepository` → `OpsProxyMetricRepository` |
| `allocator_lease_repository.py` | `ops_allocator_lease_repository.py` | `AllocatorLeaseRepository` → `OpsAllocatorLeaseRepository` |
| `lb_repository.py` | `ops_lb_repository.py` | （模块级函数保留） |
| `machine_command_repository.py` | `ops_machine_command_repository.py` | `MachineCommandRepository` → `OpsMachineCommandRepository` |
| `backend_metric_repository.py` | `ops_backend_metric_repository.py` | （模块级函数保留） |
| `token_metric_repository.py` | `ops_token_metric_repository.py` | `TokenDelta`/`TokenSum` → `OpsTokenDelta`/`OpsTokenSum` |
| `turn_latency_repository.py` | `ops_turn_latency_repository.py` | （模块级函数保留） |
| `session_record_repository.py` | `sess_record_repository.py` | `SessionRecordRepository` → `SessRecordRepository` |
| `callback_repository.py` | `cb_callback_repository.py` | `CallbackRepository` → `CbCallbackRepository` |
| `tool_repository.py` | `tool_definition_repository.py` | `ToolRepository` → `ToolDefinitionRepository` |

### 0.3 services 文件（函数名按实体词同步替换）
| 旧文件 | 新文件 |
|---|---|
| `cluster_service.py` | `bas_cluster_service.py` |
| `instances_service.py` | `bas_instance_service.py` |
| `instance_registry.py` | `bas_instance_registry.py` |
| `instance_monitor.py` | `ops_instance_monitor.py` |
| `instance_probe.py` | `ops_instance_probe.py` |
| `instance_seed.py` | `bas_instance_seed.py` |
| `machine_service.py` | `bas_machine_service.py` |
| `machine_config_service.py` | `cfg_machine_config_service.py` |
| `machine_command_service.py` | `ops_machine_command_service.py` |
| `machine_test_service.py` | `bas_machine_test_service.py` |
| `agent_registry_service.py` | `ops_agent_registry_service.py` |
| `config_service.py` | `cfg_config_service.py` |
| `draft_service.py` | `cfg_draft_service.py` |
| `front_setting_service.py` | `cfg_front_setting_service.py` |
| `front_setting_catalog.py` | `cfg_front_setting_catalog.py` |
| `template_service.py` | `cfg_template_service.py` |
| `release_service.py` | `cfg_release_service.py` |
| `param_schema_service.py` | `cfg_param_schema_service.py` |
| `pipeline_document_service.py` | `pipe_document_service.py` |
| `pipeline_agent_sync_service.py` | `pipe_agent_sync_service.py` |
| `pipeline_diff_service.py` | `pipe_diff_service.py` |
| `pipeline_validate_service.py` | `pipe_validate_service.py` |
| `pipeline_metrics_service.py` | `pipe_metrics_service.py` |
| `model_registry_sync_service.py` | `mdl_registry_sync_service.py` |
| `service_registry_service.py` | `mdl_service_registry_service.py` |
| `session_record_service.py` | `sess_record_service.py` |
| `callback_service.py` | `cb_callback_service.py` |
| `tool_service.py` | `tool_definition_service.py` |
| `lb_service.py` | `ops_lb_service.py` |
| `lb_policy_service.py` | `ops_lb_policy_service.py` |
| `route_log_writer.py` | `ops_route_log_writer.py` |
| `token_analytics_service.py` | `ops_token_analytics_service.py` |
| `backend_metric_repository` 无对应 service | — |
| `turn_latency_service.py` | `ops_turn_latency_service.py` |
| `turn_latency_indexer.py` | `ops_turn_latency_indexer.py` |
| `allocator.py` | `ops_allocator.py` |
| `allocator_store.py` | `ops_allocator_store.py` |
| `db_allocator_store.py` | `ops_db_allocator_store.py` |
| `allocator_lease` service 无独立文件 | — |
| `voice_service.py` | `bas_voice_service.py` |
| `voice_precompute.py` | `bas_voice_precompute.py` |

### 0.4 routers 文件（路由路径字符串保持不变，前端零改动）
| 旧文件 | 新文件 |
|---|---|
| `clusters.py` | `bas_clusters.py` |
| `instances.py` | `bas_instances.py` |
| `machines.py` | `bas_machines.py` |
| `voices.py` | `bas_voices.py` |
| `agent.py` | `ops_agent.py` |
| `config.py` | `cfg_config.py` |
| `profiles.py` | `cfg_profiles.py` |
| `settings.py` | `cfg_front_settings.py` |
| `audit.py` | `ops_audit.py` |
| `lb.py` | `ops_lb.py` |
| `tokens.py` | `ops_tokens.py` |
| `traffic.py` | `ops_traffic.py` |
| `turn_latency.py` | `ops_turn_latency.py` |
| `pipeline.py` | `pipe_pipeline.py` |
| `models.py` | `mdl_models.py` |
| `services.py` | `mdl_services.py` |
| `sessions_records.py` | `sess_records.py` |
| `callbacks.py` | `cb_callbacks.py` |
| `tools.py` | `tool_definitions.py` |
| `templates.py` | `cfg_templates.py` |
| `releases.py` | `cfg_releases.py` |

### 0.4b schemas 文件与类（请求/响应模型同步前缀化）
| 旧文件 | 新文件 | 旧类 → 新类（前缀替换） |
|---|---|---|
| `cluster.py` | `bas_cluster.py` | `ClusterCreate`→`BasClusterCreate`；`ClusterUpdate`→`BasClusterUpdate` |
| `instance.py` | `bas_instance.py` | `InstanceCreate`→`BasInstanceCreate`；`InstanceBinding`→`BasInstanceBinding` |
| `machine.py` | `bas_machine.py` | `WorkloadsPut`→`BasWorkloadsPut`；`MachineDraftPut`→`BasMachineDraftPut`；`MachineDeployIn`→`BasMachineDeployIn`；`MachineCommandIn`→`OpsMachineCommandIn`；`MachineTestIn`→`BasMachineTestIn` |
| `voices.py` | `bas_voice.py` | `VoiceDuplicateRequest`→`BasVoiceDuplicateRequest` |
| `agent.py` | `ops_agent.py` | `Agent*`→`OpsAgent*` |
| `config.py` | `cfg_config.py` | `ConfigUpdateRequest`→`CfgConfigUpdateRequest` |
| `draft.py` | `cfg_draft.py` | `DraftPatchRequest`→`CfgDraftPatchRequest`；`PublishRequest`→`CfgPublishRequest`；`RollbackRequest`→`CfgRollbackRequest` |
| `settings.py` | `cfg_front_setting.py` | `FrontSettingsUpdate`→`CfgFrontSettingsUpdate` |
| `template.py` | `cfg_template.py` | `Template*`→`CfgTemplate*` |
| `release.py` | `cfg_release.py` | `Release*`→`CfgRelease*`；`StageResultIn`→`CfgStageResultIn` |
| `pipeline.py` | `pipe_pipeline.py` | `Pipeline*`→`Pipe*`；`PipelineMergeParamRequest`→`PipeMergeParamRequest` |
| `model.py` | `mdl_model.py` | `ModelManagedUpdate`→`MdlManagedUpdate`；`AgentModelCardsIn`→`OpsAgentModelCardsIn`；`AgentModelDeploymentsIn`→`OpsAgentModelDeploymentsIn` |
| `service.py` | `mdl_service.py` | `ServiceCreate`→`MdlServiceCreate`；`ServiceUpdate`→`MdlServiceUpdate` |
| `session.py` | `sess_session.py` | `SessionUpdateRequest`→`SessUpdateRequest` |
| `session_record.py` | `sess_record.py` | `Session*`→`Sess*` |
| `callbacks.py` | `cb_callback.py` | `CallbackTargetCreate`→`CbTargetCreate` 等；`DeliveryLogOut`→`CbDeliveryLogOut` |
| `tool.py` | `tool_definition.py` | `Tool*`→`ToolDefinition*` |
| `lb.py` | `ops_lb.py` | `LbRuleCreate`→`OpsLbRuleCreate` 等 |
| `turn_latency.py` | `ops_turn_latency.py` | `TurnLatency*`→`OpsTurnLatency*` |
| `common.py`/`auth.py`/`logs.py`/`smart_settings.py` | 保留 | 无实体前缀冲突 |

### 0.5 函数名替换规则（跨 services/routers/repositories/schemas/tests）
- 实体词映射：`cluster→bas_cluster`、`instance→bas_instance`、`machine→bas_machine`、
  `voice→bas_voice`、`config→cfg_config`、`draft→cfg_draft`、`version→cfg_version`、
  `template→cfg_template`、`release→cfg_release`、`front→cfg_front`、
  `pipeline→pipe`、`model→mdl`、`service→mdl_service`、`session→sess`、
  `callback→cb_callback`、`tool→tool_definition`、`lb→ops_lb`、
  `token→ops_token`、`audit→ops_audit`、`latency→ops_latency`、
  `metric→ops_metric`、`lease→ops_lease`、`workload→ops_workload`、`command→ops_command`。
- 仅替换标识符中的整词片段（正则词边界），不替换字符串字面量、路由路径、JSON 键。
- 例：`list_instances` → `list_bas_instances`；`get_cluster` → `get_bas_cluster`；
  `merge_param_draft` → `merge_pipe_draft`；`upsert_card` → `upsert_mdl_card`。

## 1. 表名映射（旧 → 新）

### bas_ 基础实体
| 旧 | 新 | 说明 |
|---|---|---|
| `param_cluster` | `bas_cluster` | 集群（身份键 name） |
| `param_instance` | `bas_instance` | 运行时实例（身份键 instance_id） |
| `param_machine` | `bas_machine` | 机器（身份键 machine_id） |
| `param_user` | `bas_user` | 控制台用户 |
| `voices` | `bas_voice` | 音色（身份键 id=ULID） |

### cfg_ 配置
| 旧 | 新 | 说明 |
|---|---|---|
| `param_config` | `cfg_config` | 全局配置键值 |
| `param_version` | `cfg_version` | 发布版本（profile+version） |
| `param_front_setting` | `cfg_front_setting` | 前端设置 |
| `param_machine_config` | `cfg_machine_value` | 机器实测定值 |
| `param_machine_draft` | `cfg_machine_draft` | 机器待下发值 |
| `param_agent_config_version` | `cfg_agent_config_version` | agent 配置版本 |
| `param_template` | `cfg_template` | 配置模板 |
| `param_release` | `cfg_release` | 发布单 |
| `param_draft` | **合并进 `pipe_draft`** | patch 成为 `pipe_draft.patch` 列 |

### pipe_ 流水线
| 旧 | 新 | 说明 |
|---|---|---|
| `pipeline_draft` | `pipe_draft` | 含 `document` + 吸收的 `patch` |
| `pipeline_engine_snapshot` | `pipe_engine_snapshot` | 含 `catalog/graph/engine_info` + 吸收的 `payload_digest/state/reported_at` |
| `pipeline_turn_event` | `pipe_turn_event` | 每轮事件归档 |

### mdl_ 模型服务
| 旧 | 新 | 说明 |
|---|---|---|
| `model_backend` | `mdl_backend` | 后端能力/参数 schema |
| `model_card` | `mdl_card` | 模型卡 |
| `service_registry` | `mdl_service` | 注册服务 |
| `model_deployment` | `mdl_deployment` | 机器+模型+服务部署关系 |
| `model_report` | **合并进 `pipe_engine_snapshot`** | 心跳摘要并入快照 |

### ops_ 运维观测
| 旧 | 新 | 说明 |
|---|---|---|
| `param_machine_workload` | `ops_workload` | 机器负载 |
| `param_instance_runtime` | `ops_instance_runtime` | 实例运行时状态 |
| `param_instance_metric` | `ops_instance_metric` | 实例周期采样 |
| `param_proxy_metric` | `ops_proxy_metric` | 代理指标 |
| `param_allocator_lease` | `ops_allocator_lease` | 分配租约 |
| `param_lb_rule` | `ops_lb_rule` | LB 规则 |
| `param_lb_affinity` | `ops_lb_affinity` | 粘性亲和 |
| `param_lb_route_log` | `ops_lb_route_log` | 路由日志 |
| `param_machine_command` | `ops_machine_command` | 机器命令队列 |
| `param_backend_metric` | `ops_backend_metric` | 后端调用指标 |
| `param_token_metric` | `ops_token_metric` | token 指标 |
| `turn_latency` | `ops_turn_latency` | 轮次延迟 |
| `param_audit` | `ops_audit` | 操作审计 |

### sess_ 会话 / cb_ 回调 / tool_ 工具
| 旧 | 新 |
|---|---|
| `param_session_record` | `sess_record` |
| `param_session_message` | `sess_message` |
| `param_session_clip` | `sess_clip` |
| `callback_target` | `cb_target` |
| `callback_delivery_log` | `cb_delivery_log` |
| `ai_console_tool` | `tool_definition` |
| `ai_console_calendar_event` | `tool_calendar_event` |

## 2. 外键清单（全部显式命名 `fk_<子表>_<列>_<父表>`）

| 子表.列 | 父表.列 | ON DELETE | 迁移前清理 |
|---|---|---|---|
| `bas_machine.cluster_id` | `bas_cluster.name` | SET NULL | `''` → `'default'`，确保 `default` 行存在 |
| `bas_instance.cluster_id` | `bas_cluster.name` | SET DEFAULT | 同上 |
| `bas_instance.machine_id` | `bas_machine.machine_id` | SET NULL | 孤儿置 NULL |
| `cfg_machine_value.machine_id` | `bas_machine.machine_id` | CASCADE | 删孤儿 |
| `cfg_machine_draft.machine_id` | `bas_machine.machine_id` | CASCADE | 删孤儿 |
| `cfg_agent_config_version.machine_id` | `bas_machine.machine_id` | CASCADE | 删孤儿 |
| `cfg_release.cluster_id` | `bas_cluster.name` | SET DEFAULT | `''` → `'default'` |
| `pipe_engine_snapshot.machine_id` | `bas_machine.machine_id` | CASCADE | 删孤儿 |
| `mdl_card.backend_name` | `mdl_backend.backend_name` | SET NULL | `''` 置 NULL 或建占位 |
| `mdl_service.machine_id` | `bas_machine.machine_id` | SET NULL | 孤儿置 NULL |
| `mdl_service.model_card_id` | `mdl_card.model_id` | SET NULL | 孤儿置 NULL |
| `mdl_deployment.machine_id` | `bas_machine.machine_id` | CASCADE | 删孤儿 |
| `mdl_deployment.model_card_id` | `mdl_card.model_id` | CASCADE | 删孤儿 |
| `mdl_deployment.service_id` | `mdl_service.service_id` | CASCADE | 删孤儿 |
| `ops_workload.machine_id` | `bas_machine.machine_id` | CASCADE | 删孤儿 |
| `ops_instance_runtime.instance_id` | `bas_instance.instance_id` | CASCADE | 删孤儿 |
| `ops_instance_metric.instance_id` | `bas_instance.instance_id` | CASCADE | 删孤儿 |
| `ops_proxy_metric.instance_id` | `bas_instance.instance_id` | CASCADE | 删孤儿 |
| `ops_allocator_lease.instance_id` | `bas_instance.instance_id` | CASCADE | 删孤儿 |
| `ops_lb_affinity.machine_id` | `bas_machine.machine_id` | SET NULL | 孤儿置 NULL |
| `ops_lb_affinity.instance_id` | `bas_instance.instance_id` | SET NULL | 孤儿置 NULL |
| `ops_lb_affinity.rule_id` | `ops_lb_rule.id` | SET NULL | 孤儿置 NULL |
| `ops_lb_route_log.rule_id` | `ops_lb_rule.id` | SET NULL | 孤儿置 NULL |
| `ops_lb_route_log.instance_id` | `bas_instance.instance_id` | SET NULL | 孤儿置 NULL |
| `ops_machine_command.machine_id` | `bas_machine.machine_id` | CASCADE | 删孤儿 |
| `ops_backend_metric.machine_id` | `bas_machine.machine_id` | CASCADE | 删孤儿 |
| `ops_token_metric.machine_id` | `bas_machine.machine_id` | CASCADE | 删孤儿 |
| `ops_token_metric.workload_id` | `ops_workload.id` | SET NULL | 孤儿置 NULL |
| `ops_turn_latency.machine_id` | `bas_machine.machine_id` | SET NULL | 孤儿置 NULL |
| `ops_turn_latency.instance_id` | `bas_instance.instance_id` | SET NULL | 孤儿置 NULL |
| `ops_audit.(profile,version)` | `cfg_version.(profile,version)` | SET NULL | 版本已删则 version 置 NULL |
| `sess_record.user_id` | `bas_user.username` | SET NULL | `''` 置 NULL |
| `sess_record.instance_id` | `bas_instance.instance_id` | SET NULL | `''` 置 NULL |
| `sess_message.session_id` | `sess_record.id` | CASCADE | 已有（补命名） |
| `sess_clip.session_id` | `sess_record.id` | CASCADE | 已有（补命名） |
| `cb_delivery_log.target_id` | `cb_target.id` | SET NULL | 已有（补命名） |

保持软引用（类型不匹配，不加 FK）：`cfg_release.profile_version`（String vs Integer）。

## 3. 合并语义

- `pipe_draft` 新增 `patch JSON NOT NULL DEFAULT {}`，承载原 `param_draft.patch`。
  `DraftRepository` 改为读写 `pipe_draft` 行的 `patch` 列；`merge_param_draft`
  把 `patch` 应用到 `document` 后**清空 patch**（不再删行）；`voice_service.references`
  改读 `pipe_draft.patch`。
- `pipe_engine_snapshot` 新增 `payload_digest/state/reported_at`，承载原
  `model_report`；`model_report` 原无业务代码使用，仅迁移数据。

## 4. 技术约束

- 历史迁移 0001–0029 **不改**（不可变历史）；新迁移 0030 做 rename + 合并 + 清理 + FK。
- PostgreSQL：`ALTER TABLE ... ADD CONSTRAINT ...`；
  SQLite：`ALTER TABLE ADD CONSTRAINT` 不支持，0030 按 dialect 跳过（测试用 `create_all`，FK 由 ORM 提供）。
- `init-*.sql` 由 `scripts/dump_schema_sql.py` 从 `alembic upgrade head --sql` 重新生成；SQLite 版头部注明不含 FK。
- 命名规范由 `app/db/base.py` 的 `MetaData(naming_convention=...)` 统一提供。

## 5. 执行阶段（全部完成 2026-11-30）

1. ✅ `Base` 加 naming_convention（fk/ix/uq/ck/pk 统一命名）。
2. ✅ 40 张模型表改模块前缀 `__tablename__`；37 个具名外键（含 1 个复合 FK）全部落到 ORM；`param_draft`/`model_report` 合并删除。
3. ✅ 文件/类/函数全符号重命名（models/repositories/schemas/services/routers，脚本见 `backend/scripts/rename_*.py`）；`models/__init__.py`、`comments.py` 同步。
4. ✅ 业务代码适配：全符号引用、模块别名、路由注册、草稿合并语义（`CfgDraftRepository`→`PipeDraftRepository.patch`）。
5. ✅ 新迁移 `0030_normalize_schema.py`：rename + 合并 + 孤儿清理 + PG 全量 FK + 可逆 downgrade；SQLite 在线迁移实测通过。
6. ✅ 重新生成 `init-sqlite.sql` / `init-postgresql.sql`（0029 加 `copy_from` 以支持 SQLite 离线渲染）。
7. ✅ 测试：模型 40 表/37 FK，`compileall` 0 错；最终全量 **923 passed / 11 failed**。11 个失败均为既有环境问题（缺本地 `config/prod.yaml`、权限码基线漂移、`hot_update_service.httpx` 测试漂移），与本次重构无关。

## 5b. 全库中文注释（0031，2026-11-30 完成）

- `app/models/comments.py` 作为单一事实源：`TABLE_COMMENTS` / `COLUMN_COMMENTS` 覆盖全部 40 表与所有字段（含合并来的 `pipe_draft.patch`、`pipe_engine_snapshot.payload_digest/state/reported_at`），`test_comments.py` 覆盖率闸 5 passed。
- 新增迁移 `0031_refresh_comments`：以 PG `COMMENT ON TABLE/COLUMN` 全量重刷（幂等，SQLite no-op），解决 0030 重命名后新列无注释的问题。
- 已应用到本地 `s2s_db`（`version_num=0031_refresh_comments`）；PG 实测 **0 张表、0 个字段缺注释**，抽查 `bas_cluster`/`pipe_draft.patch` 中文正确。
- `init-*.sql` 重新生成，含 0031 注释语句。

## 6. 部署注意

- 上线前必须备份 `s2s_db`：0030 会重命名 40 张表并删除 `model_report`/`param_draft` 两张表（数据已并入 `pipe_engine_snapshot`/`pipe_draft`）。
- 孤儿清理策略：cluster 空串→`default` 并 seed；不可达 machine/instance 的明细行 CASCADE 删除或引用置空；模型卡引用缺失 backend 时**补建 backend 占位行**（`kind='unknown'`, `source='orphan_seed'`），保留模型卡数据（详见迁移 `FKS` 表）。
- 生产为 PostgreSQL，FK 在 PG 下完整创建；SQLite 下 FK 由 ORM `create_all` 提供。
