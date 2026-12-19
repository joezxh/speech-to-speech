# 附录 B · HTTP 端点 × 前端/Agent 调用 × 测试 全量交叉引用清单

> AST + 静态正则生成（只读，未运行服务）。已处理：多行调用、嵌套泛型、本地 URL helper（如 `draft(p)`、`path(name)`）、模板内嵌 helper、`baseURL=/api/v1` 相对路径、裸 axios `/api/*`、同形路由按字面段优先精确匹配；已排除 `*.spec/*.test`。
> 仍无法识别：运行时字符串拼接、变量间接传递 URL、引擎/第三方/定时任务/访问日志中的调用。**「无静态调用」≠ 可删除**，须结合访问日志与 Agent/引擎契约复核。

- 后端端点总数：**220**；前端调用点：**179**；仓内 Agent 调用点：**15**
- 无静态前端调用：**53**；其中前端/Agent/测试均无引用：**4**


## G1 部署参数 · 机器/草稿/实际值/Agent 同步（40 端点）

| 方法 | 完整路径 | Handler（位置） | 前端调用点 | Agent/仓内调用 | 测试引用 |
|---|---|---|---|---|---|
| `GET` | `/api/v1/agent/commands` | `pull_commands`<br>`app/routers/ops_agent.py:162` | **— 无 —** | `agent/client.py:70` `GET /api/v1/agent/commands` | `tests/integration/test_machine_command_api.py`<br>`tests/integration/test_machine_test_api.py`<br>`tests/integration/test_pipeline_inspect.py` |
| `POST` | `/api/v1/agent/commands/{command_id}/report` | `report_command`<br>`app/routers/ops_agent.py:184` | **— 无 —** | `agent/client.py:82` `POST /api/v1/agent/commands/{p}/report` | `tests/integration/test_machine_command_api.py`<br>`tests/integration/test_machine_test_api.py` |
| `GET` | `/api/v1/agent/config` | `pull_config`<br>`app/routers/ops_agent.py:71` | **— 无 —** | `agent/client.py:37` `GET /api/v1/agent/config` | `tests/unit/test_agent_config_flow.py` |
| `POST` | `/api/v1/agent/config/ack` | `ack_config`<br>`app/routers/ops_agent.py:99` | **— 无 —** | `agent/client.py:59` `POST /api/v1/agent/config/ack` | `tests/unit/test_agent_config_flow.py` |
| `POST` | `/api/v1/agent/config/report` | `report_config`<br>`app/routers/ops_agent.py:88` | **— 无 —** | `agent/client.py:49` `POST /api/v1/agent/config/report` | `tests/unit/test_agent_config_flow.py` |
| `POST` | `/api/v1/agent/heartbeat` | `heartbeat`<br>`app/routers/ops_agent.py:60` | **— 无 —** | `agent/client.py:24` `POST /api/v1/agent/heartbeat` | `tests/integration/test_agent_endpoints.py`<br>`tests/integration/test_pipeline_inspect.py` |
| `POST` | `/api/v1/agent/instances/drain` | `agent_set_drain`<br>`app/routers/ops_agent.py:228` | **— 无 —** | `agent/client.py:93` `POST /api/v1/agent/instances/drain` | `tests/integration/test_machine_command_api.py` |
| `POST` | `/api/v1/agent/instances/probe` | `agent_probe_instances`<br>`app/routers/ops_agent.py:254` | **— 无 —** | `agent/client.py:125` `POST /api/v1/agent/instances/probe` | — |
| `POST` | `/api/v1/agent/logs` | `agent_upload_logs`<br>`app/routers/ops_agent.py:270` | **— 无 —** | `agent/client.py:104` `POST /api/v1/agent/logs` | `tests/integration/test_agent_logs_api.py` |
| `POST` | `/api/v1/agent/model-cards` | `report_model_cards`<br>`app/routers/ops_agent.py:132` | **— 无 —** | `agent/client.py:145` `POST /api/v1/agent/model-cards` | `tests/integration/test_agent_model_cards.py` |
| `POST` | `/api/v1/agent/model-deployments` | `report_model_deployments`<br>`app/routers/ops_agent.py:147` | **— 无 —** | `agent/client.py:155` `POST /api/v1/agent/model-deployments` | `tests/integration/test_agent_model_cards.py` |
| `POST` | `/api/v1/agent/pipeline/report` | `report_pipeline`<br>`app/routers/ops_agent.py:110` | **— 无 —** | `agent/client.py:135` `POST /api/v1/agent/pipeline/report` | `tests/integration/test_pipeline_inspect.py` |
| `POST` | `/api/v1/agent/register` | `register`<br>`app/routers/ops_agent.py:54` | **— 无 —** | `agent/client.py:17` `POST /api/v1/agent/register` | `tests/integration/test_agent_endpoints.py`<br>`tests/integration/test_agent_logs_api.py`<br>`tests/integration/test_agent_model_cards.py` |
| `POST` | `/api/v1/agent/turn-latency` | `report_turn_latency`<br>`app/routers/ops_agent.py:284` | **— 无 —** | `agent/client.py:115` `POST /api/v1/agent/turn-latency` | — |
| `GET` | `/api/v1/machines` | `list_bas_machines`<br>`app/routers/bas_machines.py:115` | `api/machines.ts:128` `'/machines'` | — | `tests/integration/test_machine_agent_sync_api.py`<br>`tests/integration/test_machine_command_api.py`<br>`tests/integration/test_machine_test_api.py` |
| `POST` | `/api/v1/machines` | `create_bas_machine`<br>`app/routers/bas_machines.py:147` | `api/machines.ts:144` `'/machines'` | — | `tests/integration/test_machine_agent_sync_api.py`<br>`tests/integration/test_machine_command_api.py`<br>`tests/integration/test_machine_test_api.py` |
| `POST` | `/api/v1/machines/auto-register` | `auto_register`<br>`app/routers/bas_machines.py:382` | **— 无 —** | — | `tests/integration/test_machines_api.py` |
| `GET` | `/api/v1/machines/pipeline-overview` | `list_machines_pipeline_overview`<br>`app/routers/bas_machines.py:58` | `api/machines.ts:102` `'/machines/pipeline-overview'` | — | `tests/integration/test_machines_pipeline_overview.py` |
| `POST` | `/api/v1/machines/register-test` | `register_test`<br>`app/routers/bas_machines.py:351` | `api/machines.ts:176` `'/machines/register-test'` | — | `tests/integration/test_machines_api.py` |
| `GET` | `/api/v1/machines/relation` | `list_machine_relations`<br>`app/routers/bas_machines.py:86` | `api/machines.ts:109` `'/machines/relation'` | — | `tests/integration/test_machines_relation_api.py` |
| `GET` | `/api/v1/machines/{machine_id}` | `get_bas_machine`<br>`app/routers/bas_machines.py:135` | `api/machines.ts:131` ``/machines/${id}`` | — | `tests/integration/test_machine_agent_sync_api.py`<br>`tests/integration/test_machine_command_api.py`<br>`tests/integration/test_machine_test_api.py` |
| `PUT` | `/api/v1/machines/{machine_id}` | `update_bas_machine`<br>`app/routers/bas_machines.py:161` | `api/machines.ts:147` ``/machines/${id}`` | — | `tests/integration/test_machine_agent_sync_api.py`<br>`tests/integration/test_machine_command_api.py`<br>`tests/integration/test_machine_test_api.py` |
| `DELETE` | `/api/v1/machines/{machine_id}` | `delete_bas_machine`<br>`app/routers/bas_machines.py:175` | `api/machines.ts:149` ``/machines/${id}`` | — | `tests/integration/test_machine_agent_sync_api.py`<br>`tests/integration/test_machine_command_api.py`<br>`tests/integration/test_machine_test_api.py` |
| `POST` | `/api/v1/machines/{machine_id}/agent-sync` | `agent_sync`<br>`app/routers/bas_machines.py:463` | `api/machineConfig.ts:190` ``/machines/${machineId}/agent-sync?timeoutSec=${timeoutSec}`` | — | `tests/integration/test_machine_agent_sync_api.py` |
| `GET` | `/api/v1/machines/{machine_id}/agent-sync/latest` | `get_agent_sync_latest`<br>`app/routers/bas_machines.py:489` | `api/machineConfig.ts:194` ``/machines/${machineId}/agent-sync/latest`` | — | `tests/integration/test_machine_agent_sync_api.py` |
| `GET` | `/api/v1/machines/{machine_id}/agent-sync/progress` | `get_agent_sync_progress`<br>`app/routers/bas_machines.py:501` | `api/machineConfig.ts:196` ``/machines/${machineId}/agent-sync/progress`` | — | `tests/integration/test_machine_agent_sync_api.py` |
| `POST` | `/api/v1/machines/{machine_id}/commands` | `issue_command`<br>`app/routers/bas_machines.py:303` | `api/machineConfig.ts:199` ``/machines/${machineId}/commands``<br>`api/machineConfig.ts:204` ``/machines/${machineId}/commands``<br>`api/machineConfig.ts:210` ``/machines/${machineId}/commands``<br>`api/machineConfig.ts:215` ``/machines/${machineId}/commands``<br>(+1) | — | `tests/integration/test_machine_command_api.py` |
| `GET` | `/api/v1/machines/{machine_id}/commands` | `list_commands`<br>`app/routers/bas_machines.py:333` | `api/machineConfig.ts:201` ``/machines/${machineId}/commands``<br>`api/machines.ts:160` ``/machines/${machineId}/commands`` | — | `tests/integration/test_machine_command_api.py` |
| `GET` | `/api/v1/machines/{machine_id}/config` | `config_view`<br>`app/routers/bas_machines.py:215` | `api/machineConfig.ts:178` ``/machines/${machineId}/config`` | — | — |
| `POST` | `/api/v1/machines/{machine_id}/deploy` | `deploy_config`<br>`app/routers/bas_machines.py:280` | `api/machineConfig.ts:185` ``/machines/${machineId}/deploy`` | — | — |
| `GET` | `/api/v1/machines/{machine_id}/draft` | `get_draft`<br>`app/routers/bas_machines.py:241` | `api/machineConfig.ts:180` ``/machines/${machineId}/draft`` | — | — |
| `PUT` | `/api/v1/machines/{machine_id}/draft` | `put_draft`<br>`app/routers/bas_machines.py:251` | `api/machineConfig.ts:182` ``/machines/${machineId}/draft`` | — | — |
| `DELETE` | `/api/v1/machines/{machine_id}/draft` | `clear_draft`<br>`app/routers/bas_machines.py:269` | `api/machineConfig.ts:183` ``/machines/${machineId}/draft`` | — | — |
| `GET` | `/api/v1/machines/{machine_id}/drift` | `drift_view`<br>`app/routers/bas_machines.py:228` | `api/machineConfig.ts:179` ``/machines/${machineId}/drift`` | — | — |
| `GET` | `/api/v1/machines/{machine_id}/pipeline-overview` | `get_machine_pipeline_overview`<br>`app/routers/bas_machines.py:68` | `api/machines.ts:105` ``/machines/${encodeURIComponent(machineId)}/pipeline-overview`` | — | `tests/integration/test_machines_pipeline_overview.py` |
| `POST` | `/api/v1/machines/{machine_id}/pipelines/{instance_id}/pull` | `pull_pipeline`<br>`app/routers/bas_machines.py:395` | `api/machineConfig.ts:187` ``/machines/${machineId}/pipelines/${instanceId}/pull`` | — | `tests/integration/test_machines_pipeline_pull.py` |
| `GET` | `/api/v1/machines/{machine_id}/relation` | `get_machine_relation`<br>`app/routers/bas_machines.py:96` | `api/machines.ts:115` ``/machines/${encodeURIComponent(machineId)}/relation`` | — | `tests/integration/test_machines_relation_api.py` |
| `POST` | `/api/v1/machines/{machine_id}/test` | `test_machine`<br>`app/routers/bas_machines.py:361` | `api/machines.ts:182` ``/machines/${machineId}/test`` | — | `tests/integration/test_machine_test_api.py` |
| `GET` | `/api/v1/machines/{machine_id}/workloads` | `list_ops_workloads`<br>`app/routers/bas_machines.py:187` | `api/machines.ts:166` ``/machines/${id}/workloads`` | — | `tests/integration/test_machines_api.py` |
| `PUT` | `/api/v1/machines/{machine_id}/workloads` | `replace_ops_workloads`<br>`app/routers/bas_machines.py:200` | `api/machines.ts:169` ``/machines/${id}/workloads`` | — | `tests/integration/test_machines_api.py` |

## G2 部署参数 · 全局配置 / 前台设置 / 智能设置（8 端点）

| 方法 | 完整路径 | Handler（位置） | 前端调用点 | Agent/仓内调用 | 测试引用 |
|---|---|---|---|---|---|
| `GET` | `/api/v1/config` | `get_config`<br>`app/routers/cfg_config.py:33` | **— 无 —** | — | `tests/demo/test_config_api.py`<br>`tests/integration/test_console_config_api.py`<br>`tests/unit/test_agent_config_flow.py` |
| `PUT` | `/api/v1/config` | `update_config`<br>`app/routers/cfg_config.py:51` | **— 无 —** | — | `tests/demo/test_config_api.py`<br>`tests/integration/test_console_config_api.py`<br>`tests/unit/test_agent_config_flow.py` |
| `GET` | `/api/v1/config/schema` | `get_config_schema`<br>`app/routers/cfg_config.py:45` | **— 无 —** | — | `tests/integration/test_console_config_api.py` |
| `GET` | `/api/v1/settings/front` | `get_front`<br>`app/routers/cfg_front_settings.py:25` | `api/settings.ts:61` `'/settings/front'` | — | `tests/integration/test_settings_api.py` |
| `PUT` | `/api/v1/settings/front` | `put_front`<br>`app/routers/cfg_front_settings.py:30` | `api/settings.ts:63` `'/settings/front'` | — | `tests/integration/test_settings_api.py` |
| `POST` | `/api/v1/settings/front/reset` | `reset_front`<br>`app/routers/cfg_front_settings.py:43` | `api/settings.ts:64` `'/settings/front/reset'` | — | `tests/integration/test_settings_api.py` |
| `POST` | `/api/v1/smart-settings/analyze` | `analyze`<br>`app/routers/smart_settings.py:36` | `api/smartSettings.ts:47` `'/smart-settings/analyze'` | — | `tests/integration/test_smart_settings_api.py` |
| `POST` | `/api/v1/smart-settings/fetch` | `fetch`<br>`app/routers/smart_settings.py:23` | `api/smartSettings.ts:45` `'/smart-settings/fetch'` | — | `tests/integration/test_smart_settings_api.py` |

## G3 部署参数 · 参数模板 cfg_template（5 端点）

| 方法 | 完整路径 | Handler（位置） | 前端调用点 | Agent/仓内调用 | 测试引用 |
|---|---|---|---|---|---|
| `GET` | `/api/v1/templates` | `list_cfg_templates`<br>`app/routers/cfg_templates.py:23` | `api/templates.ts:50` `'/templates'` | — | `tests/integration/test_pipeline_bindings_api.py`<br>`tests/integration/test_pipeline_template_actions.py`<br>`tests/integration/test_pipeline_templates_api.py` |
| `POST` | `/api/v1/templates` | `create_cfg_template`<br>`app/routers/cfg_templates.py:48` | `api/templates.ts:52` `'/templates'` | — | `tests/integration/test_pipeline_bindings_api.py`<br>`tests/integration/test_pipeline_template_actions.py`<br>`tests/integration/test_pipeline_templates_api.py` |
| `GET` | `/api/v1/templates/{template_id}` | `get_cfg_template`<br>`app/routers/cfg_templates.py:36` | `api/templates.ts:51` ``/templates/${id}`` | — | `tests/integration/test_templates_api.py` |
| `PUT` | `/api/v1/templates/{template_id}` | `update_cfg_template`<br>`app/routers/cfg_templates.py:60` | `api/templates.ts:53` ``/templates/${id}`` | — | `tests/integration/test_templates_api.py` |
| `DELETE` | `/api/v1/templates/{template_id}` | `delete_cfg_template`<br>`app/routers/cfg_templates.py:75` | `api/templates.ts:54` ``/templates/${id}`` | — | `tests/integration/test_templates_api.py` |

## G4 管线管理 · 管线模板与绑定（11 端点）

| 方法 | 完整路径 | Handler（位置） | 前端调用点 | Agent/仓内调用 | 测试引用 |
|---|---|---|---|---|---|
| `GET` | `/api/v1/pipeline/templates` | `list_pipe_templates`<br>`app/routers/pipe_templates.py:63` | `features/pipeline/api/pipelineManage.ts:180` `'/pipeline/templates'` | — | `tests/integration/test_pipeline_bindings_api.py`<br>`tests/integration/test_pipeline_template_actions.py`<br>`tests/integration/test_pipeline_templates_api.py` |
| `POST` | `/api/v1/pipeline/templates` | `create_pipe_template`<br>`app/routers/pipe_templates.py:89` | `features/pipeline/api/pipelineManage.ts:185` `'/pipeline/templates'` | — | `tests/integration/test_pipeline_bindings_api.py`<br>`tests/integration/test_pipeline_template_actions.py`<br>`tests/integration/test_pipeline_templates_api.py` |
| `POST` | `/api/v1/pipeline/templates/validate` | `validate_pipe_template_document`<br>`app/routers/pipe_templates.py:71` | `features/pipeline/api/pipelineManage.ts:194` `'/pipeline/templates/validate'` | — | — |
| `GET` | `/api/v1/pipeline/templates/{template_id}` | `get_pipe_template`<br>`app/routers/pipe_templates.py:80` | `features/pipeline/api/pipelineManage.ts:182` ``/pipeline/templates/${id}`` | — | — |
| `PUT` | `/api/v1/pipeline/templates/{template_id}` | `update_pipe_template`<br>`app/routers/pipe_templates.py:108` | `features/pipeline/api/pipelineManage.ts:188` ``/pipeline/templates/${id}`` | — | — |
| `DELETE` | `/api/v1/pipeline/templates/{template_id}` | `delete_pipe_template`<br>`app/routers/pipe_templates.py:216` | `features/pipeline/api/pipelineManage.ts:191` ``/pipeline/templates/${id}`` | — | — |
| `POST` | `/api/v1/pipeline/templates/{template_id}/apply-draft` | `apply_pipe_template_draft`<br>`app/routers/pipe_templates.py:129` | `features/pipeline/api/pipelineManage.ts:197` ``/pipeline/templates/${id}/apply-draft`` | — | — |
| `GET` | `/api/v1/pipeline/templates/{template_id}/bindings` | `get_pipe_template_bindings`<br>`app/routers/pipe_templates.py:144` | `features/pipeline/api/pipelineManage.ts:201` ``/pipeline/templates/${id}/bindings`` | — | — |
| `POST` | `/api/v1/pipeline/templates/{template_id}/bindings/apply-recommended` | `apply_pipe_recommended`<br>`app/routers/pipe_templates.py:197` | `features/pipeline/api/pipelineManage.ts:218` ``/pipeline/templates/${id}/bindings/apply-recommended`` | — | — |
| `PUT` | `/api/v1/pipeline/templates/{template_id}/bindings/models/{block_id}` | `put_pipe_model_binding`<br>`app/routers/pipe_templates.py:154` | `features/pipeline/api/pipelineManage.ts:208` ``/pipeline/templates/${id}/bindings/models/${encodeURIComponent(blockId)}`` | — | — |
| `PUT` | `/api/v1/pipeline/templates/{template_id}/bindings/services/{target}` | `put_pipe_service_binding`<br>`app/routers/pipe_templates.py:176` | `features/pipeline/api/pipelineManage.ts:215` ``/pipeline/templates/${id}/bindings/services/${encodeURIComponent(target)}`` | — | — |

## G5 管线管理 · 草稿/发布/版本/审计（旧兼容层 cfg_profiles）（20 端点）

| 方法 | 完整路径 | Handler（位置） | 前端调用点 | Agent/仓内调用 | 测试引用 |
|---|---|---|---|---|---|
| `GET` | `/api/v1/pipeline/catalog` | `get_catalog`<br>`app/routers/pipe_pipeline.py:61` | `features/pipeline/api/pipeline.ts:29` `'/pipeline/catalog'` | — | `tests/integration/test_pipeline_draft.py` |
| `POST` | `/api/v1/pipeline/draft/merge-param` | `merge_pipe_draft`<br>`app/routers/pipe_pipeline.py:215` | `features/pipeline/api/pipeline.ts:45` `'/pipeline/draft/merge-param'` | — | `tests/integration/test_pipeline_draft.py` |
| `GET` | `/api/v1/pipeline/events` | `pipeline_events`<br>`app/routers/pipe_pipeline.py:67` | **— 无 —** | — | `tests/integration/test_pipeline_events_api.py`<br>`tests/integration/test_pipeline_events_archive.py`<br>`tests/integration/test_pipeline_replay_step.py` |
| `GET` | `/api/v1/pipeline/events/archive` | `pipeline_events_archive`<br>`app/routers/pipe_pipeline.py:119` | `features/pipeline/api/pipeline.ts:71` ``/pipeline/events/archive?${params.toString()}`` | — | `tests/integration/test_pipeline_events_archive.py` |
| `POST` | `/api/v1/pipeline/events/replay-step` | `replay_step`<br>`app/routers/pipe_pipeline.py:167` | `features/pipeline/api/pipeline.ts:80` `'/pipeline/events/replay-step'` | — | `tests/integration/test_pipeline_replay_step.py` |
| `GET` | `/api/v1/pipeline/graph` | `get_instance_graph`<br>`app/routers/pipe_pipeline.py:109` | **— 无 —** | — | `tests/integration/test_pipeline_events_api.py` |
| `GET` | `/api/v1/pipeline/pipelines` | `list_pipeline_rows`<br>`app/routers/pipe_pipeline.py:239` | `features/pipeline/api/pipelineManage.ts:171` `'/pipeline/pipelines'` | — | `tests/integration/test_pipeline_template_actions.py`<br>`tests/integration/test_pipeline_templates_api.py` |
| `GET` | `/api/v1/pipeline/pipelines/{pipeline_id}` | `get_pipeline_row_detail`<br>`app/routers/pipe_pipeline.py:249` | `features/pipeline/api/pipelineManage.ts:174` ``/pipeline/pipelines/${id}`` | — | — |
| `POST` | `/api/v1/pipeline/pipelines/{pipeline_id}/save-as-template` | `save_pipeline_as_template`<br>`app/routers/pipe_pipeline.py:263` | `features/pipeline/api/pipelineManage.ts:177` ``/pipeline/pipelines/${id}/save-as-template`` | — | — |
| `POST` | `/api/v1/pipeline/{profile}/diff` | `diff_pipeline`<br>`app/routers/pipe_pipeline.py:410` | **— 无 —** | — | `tests/integration/test_pipeline_draft.py` |
| `GET` | `/api/v1/pipeline/{profile}/draft` | `get_pipeline_draft`<br>`app/routers/pipe_pipeline.py:290` | `features/pipeline/api/pipeline.ts:35` `draft(profile)` | — | `tests/integration/test_pipeline_draft.py` |
| `PUT` | `/api/v1/pipeline/{profile}/draft` | `put_pipeline_draft`<br>`app/routers/pipe_pipeline.py:310` | `features/pipeline/api/pipeline.ts:38` `draft(profile)` | — | `tests/integration/test_pipeline_draft.py` |
| `POST` | `/api/v1/pipeline/{profile}/draft/discard` | `discard_pipeline_draft`<br>`app/routers/pipe_pipeline.py:374` | `features/pipeline/api/pipeline.ts:41` ``${draft(profile)}/discard`` | — | `tests/integration/test_pipeline_draft.py` |
| `GET` | `/api/v1/pipeline/{profile}/graph` | `get_graph`<br>`app/routers/pipe_pipeline.py:427` | `features/pipeline/api/pipeline.ts:32` ``/pipeline/${encodeURIComponent(profile)}/graph`` | — | `tests/integration/test_pipeline_draft.py` |
| `POST` | `/api/v1/pipeline/{profile}/upgrade/preview` | `upgrade_preview`<br>`app/routers/pipe_pipeline.py:421` | `features/pipeline/api/pipeline.ts:52` ``/pipeline/${encodeURIComponent(profile)}/upgrade/preview`` | — | `tests/integration/test_pipeline_draft.py` |
| `POST` | `/api/v1/pipeline/{profile}/validate` | `validate_pipeline`<br>`app/routers/pipe_pipeline.py:393` | `features/pipeline/api/pipeline.ts:49` ``/pipeline/${encodeURIComponent(profile)}/validate`` | — | `tests/integration/test_pipeline_draft.py` |
| `GET` | `/api/v1/profiles/{profile}/audit` | `get_audit`<br>`app/routers/cfg_profiles.py:66` | `api/profiles.ts:37` ``/profiles/${profile}/audit`` | — | `tests/integration/test_history.py` |
| `GET` | `/api/v1/profiles/{profile}/draft` | `get_draft`<br>`app/routers/cfg_profiles.py:22` | `api/profiles.ts:12` ``/profiles/${profile}/draft`` | — | `tests/integration/test_drafts.py` |
| `POST` | `/api/v1/profiles/{profile}/draft` | `post_draft`<br>`app/routers/cfg_profiles.py:28` | `api/profiles.ts:19` ``/profiles/${profile}/draft`` | — | `tests/integration/test_drafts.py` |
| `DELETE` | `/api/v1/profiles/{profile}/draft` | `delete_draft`<br>`app/routers/cfg_profiles.py:55` | `api/profiles.ts:22` ``/profiles/${profile}/draft`` | — | `tests/integration/test_drafts.py` |

## G6 实例 / 会话 / 事件与指标（28 端点）

| 方法 | 完整路径 | Handler（位置） | 前端调用点 | Agent/仓内调用 | 测试引用 |
|---|---|---|---|---|---|
| `GET` | `/api/v1/instances` | `get_instances`<br>`app/routers/bas_instances.py:33` | `api/instances.ts:5` `'/instances'`<br>`views/OverviewView.vue:123` `'/instances'` | — | `tests/integration/test_instances.py`<br>`tests/integration/test_instances_admin_api.py`<br>`tests/integration/test_instances_cluster.py` |
| `POST` | `/api/v1/instances` | `register_bas_instance`<br>`app/routers/bas_instances.py:95` | **— 无 —** | — | `tests/integration/test_instances.py`<br>`tests/integration/test_instances_admin_api.py`<br>`tests/integration/test_instances_cluster.py` |
| `DELETE` | `/api/v1/instances/{instance_id}` | `remove_bas_instance`<br>`app/routers/bas_instances.py:132` | **— 无 —** | — | `tests/integration/test_instances_admin_api.py`<br>`tests/integration/test_instances_hangup_api.py`<br>`tests/integration/test_instances_registration_api.py` |
| `GET` | `/api/v1/instances/{instance_id}` | `detail`<br>`app/routers/bas_instances.py:204` | `api/instances.ts:8` ``/instances/${id}`` | — | `tests/integration/test_instances_admin_api.py`<br>`tests/integration/test_instances_hangup_api.py`<br>`tests/integration/test_instances_registration_api.py` |
| `POST` | `/api/v1/instances/{instance_id}/drain` | `drain`<br>`app/routers/bas_instances.py:152` | **— 无 —** | — | `tests/integration/test_instances_admin_api.py` |
| `POST` | `/api/v1/instances/{instance_id}/hangup` | `hangup`<br>`app/routers/bas_instances.py:264` | **— 无 —** | — | `tests/integration/test_instances_hangup_api.py` |
| `PUT` | `/api/v1/instances/{instance_id}/machine` | `bind_bas_instance_machine`<br>`app/routers/bas_instances.py:44` | **— 无 —** | — | `tests/unit/test_instance_binding.py` |
| `GET` | `/api/v1/instances/{instance_id}/metrics` | `metrics`<br>`app/routers/bas_instances.py:229` | `api/instances.ts:14` ``/instances/${id}/metrics`` | — | `tests/integration/test_instances_admin_api.py` |
| `POST` | `/api/v1/instances/{instance_id}/probe` | `probe`<br>`app/routers/bas_instances.py:183` | **— 无 —** | — | — |
| `POST` | `/api/v1/instances/{instance_id}/undrain` | `undrain`<br>`app/routers/bas_instances.py:168` | **— 无 —** | — | `tests/integration/test_instances_admin_api.py` |
| `GET` | `/api/v1/session-records` | `list_sess_records`<br>`app/routers/sess_records.py:28` | `api/sessionRecords.ts:95` `'/session-records'`<br>`api/sessionRecords.ts:134` `'/api/v1/session-records'` | — | `tests/integration/test_session_clips_api.py`<br>`tests/integration/test_session_records_api.py` |
| `POST` | `/api/v1/session-records` | `save_sess_record`<br>`app/routers/sess_records.py:97` | `api/sessionRecords.ts:124` `'/session-records'`<br>`api/sessionRecords.ts:134` `'/api/v1/session-records'` | — | `tests/integration/test_session_clips_api.py`<br>`tests/integration/test_session_records_api.py` |
| `POST` | `/api/v1/session-records/batch-delete` | `delete_sess_records`<br>`app/routers/sess_records.py:133` | `api/sessionRecords.ts:152` `'/session-records/batch-delete'` | — | `tests/integration/test_session_records_api.py` |
| `GET` | `/api/v1/session-records/instances` | `instances`<br>`app/routers/sess_records.py:76` | `api/sessionRecords.ts:99` `'/session-records/instances'` | — | `tests/integration/test_session_records_api.py` |
| `GET` | `/api/v1/session-records/route-logs` | `route_logs`<br>`app/routers/sess_records.py:66` | `api/sessionRecords.ts:115` `'/session-records/route-logs'` | — | — |
| `GET` | `/api/v1/session-records/stats` | `stats`<br>`app/routers/sess_records.py:57` | `api/sessionRecords.ts:118` `'/session-records/stats'` | — | `tests/integration/test_session_records_api.py` |
| `GET` | `/api/v1/session-records/{record_id}` | `get_sess_record`<br>`app/routers/sess_records.py:85` | `api/sessionRecords.ts:121` ``/session-records/${id}`` | — | `tests/integration/test_session_clips_api.py`<br>`tests/integration/test_session_records_api.py` |
| `PATCH` | `/api/v1/session-records/{record_id}` | `update_sess_record`<br>`app/routers/sess_records.py:107` | `api/sessionRecords.ts:146` ``/session-records/${id}`` | — | `tests/integration/test_session_clips_api.py`<br>`tests/integration/test_session_records_api.py` |
| `DELETE` | `/api/v1/session-records/{record_id}` | `delete_sess_record`<br>`app/routers/sess_records.py:121` | `api/sessionRecords.ts:149` ``/session-records/${id}`` | — | `tests/integration/test_session_clips_api.py`<br>`tests/integration/test_session_records_api.py` |
| `POST` | `/api/v1/session-records/{record_id}/clips` | `upload_sess_clip`<br>`app/routers/sess_records.py:186` | `api/sessionRecords.ts:186` ``/session-records/${recordId}/clips`` | — | `tests/integration/test_session_clips_api.py` |
| `GET` | `/api/v1/session-records/{record_id}/clips/{clip_id}` | `download_sess_clip`<br>`app/routers/sess_records.py:220` | **— 无 —** | — | `tests/integration/test_session_clips_api.py` |
| `POST` | `/api/v1/session-records/{record_id}/messages/clear` | `clear_sess_messages`<br>`app/routers/sess_records.py:173` | `api/sessionRecords.ts:165` ``/session-records/${recordId}/messages/clear`` | — | — |
| `PATCH` | `/api/v1/session-records/{record_id}/messages/{message_id}` | `update_sess_message`<br>`app/routers/sess_records.py:143` | `api/sessionRecords.ts:159` ``/session-records/${recordId}/messages/${messageId}`` | — | — |
| `DELETE` | `/api/v1/session-records/{record_id}/messages/{message_id}` | `delete_sess_message`<br>`app/routers/sess_records.py:160` | `api/sessionRecords.ts:162` ``/session-records/${recordId}/messages/${messageId}`` | — | — |
| `POST` | `/api/v1/sessions/update` | `post_session_update`<br>`app/routers/sessions.py:16` | `api/sessions.ts:5` `'/sessions/update'` | — | `tests/integration/test_sessions_api.py` |
| `GET` | `/api/v1/traffic/latency-stats` | `latency_stats`<br>`app/routers/ops_traffic.py:16` | `api/traffic.ts:39` ``/traffic/latency-stats?window=${window}`` | — | `tests/integration/test_traffic_api.py` |
| `GET` | `/api/v1/traffic/settings` | `get_traffic_settings`<br>`app/routers/ops_traffic.py:26` | `api/traffic.ts:36` `'/traffic/settings'` | — | `tests/integration/test_traffic_api.py` |
| `GET` | `/api/v1/turn-latency` | `read_turn_latency`<br>`app/routers/ops_turn_latency.py:32` | `api/turn-latency.ts:23` ``/turn-latency?${turnLatencyQuery(from, to, status, limit)}`` | — | `tests/integration/test_turn_latency_api.py` |

## G7 其他已注册路由（108 端点）

<details><summary>展开</summary>

| 方法 | 完整路径 | Handler（位置） | 前端调用点 | Agent/仓内调用 | 测试引用 |
|---|---|---|---|---|---|
| `POST` | `/api/calls` | `calls`<br>`app/routers/demo/calls.py:12` | **— 无 —** | — | `tests/demo/test_calls_api.py`<br>`tests/integration/test_calls_proxy.py` |
| `GET` | `/api/config` | `get_config`<br>`app/routers/demo/config.py:11` | `api/demo.ts:26` `'/api/config'` | — | `tests/demo/test_config_api.py` |
| `GET` | `/api/me` | `get_me`<br>`app/routers/demo/me.py:13` | `api/demo.ts:32` `'/api/me'` | — | `tests/demo/test_me_api.py` |
| `POST` | `/api/queue/end` | `end`<br>`app/routers/demo/queue.py:29` | `api/demo.ts:67` `'/api/queue/end'` | — | `tests/demo/test_queue_api.py` |
| `GET` | `/api/queue/{queue_id}` | `status`<br>`app/routers/demo/queue.py:12` | **— 无 —** | — | `tests/demo/test_queue_api.py` |
| `DELETE` | `/api/queue/{queue_id}` | `leave`<br>`app/routers/demo/queue.py:20` | **— 无 —** | — | `tests/demo/test_queue_api.py` |
| `POST` | `/api/search` | `search`<br>`app/routers/demo/search.py:21` | `api/demo.ts:72` `'/api/search'` | — | `tests/demo/test_search_api.py` |
| `POST` | `/api/session` | `session`<br>`app/routers/demo/session.py:40` | `api/demo.ts:38` `'/api/session'` | — | `tests/demo/test_session_api.py` |
| `POST` | `/api/session/end` | `end`<br>`app/routers/demo/session.py:88` | `api/demo.ts:60` `'/api/session/end'` | — | `tests/demo/test_session_api.py` |
| `POST` | `/api/session/heartbeat` | `heartbeat`<br>`app/routers/demo/session.py:78` | `api/demo.ts:47` `'/api/session/heartbeat'` | — | `tests/demo/test_session_api.py` |
| `GET` | `/api/v1/audit` | `query_audit`<br>`app/routers/ops_audit.py:50` | **— 无 —** | — | `tests/integration/test_audit_api.py`<br>`tests/integration/test_history.py`<br>`tests/integration/test_templates_api.py` |
| `GET` | `/api/v1/audit/export` | `export_audit`<br>`app/routers/ops_audit.py:96` | **— 无 —** | — | `tests/integration/test_audit_api.py` |
| `POST` | `/api/v1/auth/login` | `login`<br>`app/routers/auth.py:32` | `api/auth.ts:5` `'/auth/login'` | — | `tests/integration/test_audit_api.py`<br>`tests/integration/test_auth.py`<br>`tests/integration/test_backends_api.py` |
| `GET` | `/api/v1/auth/me` | `me`<br>`app/routers/auth.py:54` | `api/auth.ts:7` `'/auth/me'` | — | `tests/integration/test_auth.py` |
| `POST` | `/api/v1/auth/refresh` | `refresh`<br>`app/routers/auth.py:48` | `api/client.ts:34` `'/api/v1/auth/refresh'` | — | — |
| `GET` | `/api/v1/backends` | `list_backends`<br>`app/routers/mdl_backends.py:18` | `api/models.ts:364` `'/backends'` | — | `tests/integration/test_backends_api.py`<br>`tests/integration/test_models_api.py`<br>`tests/integration/test_traffic_api.py` |
| `POST` | `/api/v1/backends` | `create_backend`<br>`app/routers/mdl_backends.py:41` | `api/models.ts:368` `'/backends'` | — | `tests/integration/test_backends_api.py`<br>`tests/integration/test_models_api.py`<br>`tests/integration/test_traffic_api.py` |
| `GET` | `/api/v1/backends/{backend_name}` | `get_backend`<br>`app/routers/mdl_backends.py:29` | **— 无 —** | — | `tests/integration/test_backends_api.py`<br>`tests/integration/test_models_api.py` |
| `PUT` | `/api/v1/backends/{backend_name}` | `update_backend`<br>`app/routers/mdl_backends.py:55` | `api/models.ts:372` ``/backends/${encodeURIComponent(key)}`` | — | `tests/integration/test_backends_api.py`<br>`tests/integration/test_models_api.py` |
| `DELETE` | `/api/v1/backends/{backend_name}` | `delete_backend`<br>`app/routers/mdl_backends.py:75` | `api/models.ts:376` ``/backends/${encodeURIComponent(key)}`` | — | `tests/integration/test_backends_api.py`<br>`tests/integration/test_models_api.py` |
| `GET` | `/api/v1/callbacks/logs` | `list_logs`<br>`app/routers/cb_callbacks.py:127` | `api/callbacks.ts:81` `'/callbacks/logs'` | — | `tests/integration/test_callbacks_api.py` |
| `GET` | `/api/v1/callbacks/targets` | `list_cb_targets`<br>`app/routers/cb_callbacks.py:22` | `api/callbacks.ts:57` `'/callbacks/targets'` | — | `tests/integration/test_callbacks_api.py` |
| `POST` | `/api/v1/callbacks/targets` | `create_cb_target`<br>`app/routers/cb_callbacks.py:52` | `api/callbacks.ts:60` `'/callbacks/targets'` | — | `tests/integration/test_callbacks_api.py` |
| `POST` | `/api/v1/callbacks/targets/batch` | `batch_cb_targets`<br>`app/routers/cb_callbacks.py:103` | `api/callbacks.ts:71` `'/callbacks/targets/batch'` | — | `tests/integration/test_callbacks_api.py` |
| `GET` | `/api/v1/callbacks/targets/dispatch-config` | `dispatch_config`<br>`app/routers/cb_callbacks.py:32` | **— 无 —** | — | `tests/integration/test_callbacks_api.py` |
| `GET` | `/api/v1/callbacks/targets/{target_id}` | `get_cb_target`<br>`app/routers/cb_callbacks.py:64` | **— 无 —** | — | `tests/integration/test_callbacks_api.py` |
| `PUT` | `/api/v1/callbacks/targets/{target_id}` | `update_cb_target`<br>`app/routers/cb_callbacks.py:76` | `api/callbacks.ts:63` ``/callbacks/targets/${id}`` | — | `tests/integration/test_callbacks_api.py` |
| `DELETE` | `/api/v1/callbacks/targets/{target_id}` | `delete_cb_target`<br>`app/routers/cb_callbacks.py:92` | `api/callbacks.ts:65` ``/callbacks/targets/${id}`` | — | `tests/integration/test_callbacks_api.py` |
| `POST` | `/api/v1/callbacks/targets/{target_id}/test` | `test_target`<br>`app/routers/cb_callbacks.py:115` | `api/callbacks.ts:74` ``/callbacks/targets/${id}/test`` | — | `tests/integration/test_callbacks_api.py` |
| `GET` | `/api/v1/catalog` | `get_catalog`<br>`app/routers/catalog.py:14` | `api/catalog.ts:11` `'/catalog'` | — | `tests/integration/test_catalog_api.py`<br>`tests/integration/test_pipeline_draft.py` |
| `GET` | `/api/v1/clusters` | `list_bas_clusters`<br>`app/routers/bas_clusters.py:59` | `api/clusters.ts:8` `'/clusters'` | — | `tests/integration/test_clusters_api.py` |
| `POST` | `/api/v1/clusters` | `create_bas_cluster`<br>`app/routers/bas_clusters.py:95` | `api/clusters.ts:11` `'/clusters'` | — | `tests/integration/test_clusters_api.py` |
| `GET` | `/api/v1/clusters/events` | `bas_cluster_events`<br>`app/routers/bas_clusters.py:64` | `api/clusters.ts:10` `'/clusters/events'` | — | `tests/integration/test_clusters_api.py` |
| `GET` | `/api/v1/clusters/{name}` | `get_one_cluster`<br>`app/routers/bas_clusters.py:90` | **— 无 —** | — | `tests/integration/test_clusters_api.py` |
| `PUT` | `/api/v1/clusters/{name}` | `update_bas_cluster`<br>`app/routers/bas_clusters.py:112` | `api/clusters.ts:13` `path(name)` | — | `tests/integration/test_clusters_api.py` |
| `DELETE` | `/api/v1/clusters/{name}` | `delete_bas_cluster`<br>`app/routers/bas_clusters.py:129` | `api/clusters.ts:15` `path(name)` | — | `tests/integration/test_clusters_api.py` |
| `POST` | `/api/v1/clusters/{name}/switch` | `switch_bas_cluster`<br>`app/routers/bas_clusters.py:143` | `api/clusters.ts:17` ``${path(name)}/switch`` | — | `tests/integration/test_clusters_api.py` |
| `GET` | `/api/v1/health` | `health`<br>`app/routers/health.py:22` | **— 无 —** | — | `tests/integration/test_static_mount_order.py`<br>`tests/unit/test_capability_probe.py`<br>`tests/unit/test_health.py` |
| `GET` | `/api/v1/lb/policy` | `policy`<br>`app/routers/ops_lb.py:20` | `api/lb.ts:15` `'/lb/policy'` | — | — |
| `GET` | `/api/v1/lb/route-stats` | `route_stats`<br>`app/routers/ops_lb.py:74` | `api/lb.ts:17` ``/lb/route-stats?window_s=${windowS}`` | — | — |
| `GET` | `/api/v1/lb/rules` | `list_ops_lb_rules`<br>`app/routers/ops_lb.py:27` | `api/lb.ts:16` `'/lb/rules'` | — | — |
| `POST` | `/api/v1/lb/rules` | `create_ops_lb_rule`<br>`app/routers/ops_lb.py:35` | **— 无 —** | — | — |
| `PUT` | `/api/v1/lb/rules/{rule_id}` | `update_ops_lb_rule`<br>`app/routers/ops_lb.py:49` | **— 无 —** | — | — |
| `DELETE` | `/api/v1/lb/rules/{rule_id}` | `delete_ops_lb_rule`<br>`app/routers/ops_lb.py:65` | **— 无 —** | — | — |
| `GET` | `/api/v1/live-transcripts/stream` | `stream_live_transcripts`<br>`app/routers/live_transcripts.py:30` | **— 无 —** | — | `tests/integration/test_live_transcripts.py` |
| `GET` | `/api/v1/logs` | `list_logs`<br>`app/routers/logs.py:54` | `api/logs.ts:23` ``/logs?${queryString(query)}`` | — | `tests/integration/test_agent_logs_api.py`<br>`tests/integration/test_callbacks_api.py`<br>`tests/integration/test_logs_api.py` |
| `POST` | `/api/v1/logs/analyze` | `analyze_logs`<br>`app/routers/logs.py:107` | `api/logs.ts:27` `'/logs/analyze'` | — | `tests/integration/test_logs_api.py` |
| `GET` | `/api/v1/meta-catalog/entries` | `list_entries`<br>`app/routers/meta_catalog.py:42` | `api/metaCatalog.ts:22` ``/meta-catalog/entries${toQuery(query)}`` | — | — |
| `POST` | `/api/v1/meta-catalog/entries` | `create_entry`<br>`app/routers/meta_catalog.py:87` | `api/metaCatalog.ts:28` ``/meta-catalog/entries?source=${source}`` | — | — |
| `GET` | `/api/v1/meta-catalog/entries/{row_id}` | `get_entry`<br>`app/routers/meta_catalog.py:73` | `api/metaCatalog.ts:25` ``/meta-catalog/entries/${id}?source=${source}`` | — | — |
| `PUT` | `/api/v1/meta-catalog/entries/{row_id}` | `update_entry`<br>`app/routers/meta_catalog.py:111` | `api/metaCatalog.ts:34` ``/meta-catalog/entries/${id}?source=${source}`` | — | — |
| `DELETE` | `/api/v1/meta-catalog/entries/{row_id}` | `delete_entry`<br>`app/routers/meta_catalog.py:137` | `api/metaCatalog.ts:37` ``/meta-catalog/entries/${id}?source=${source}`` | — | — |
| `POST` | `/api/v1/meta-catalog/entries/{row_id}/restore` | `restore_entry`<br>`app/routers/meta_catalog.py:160` | `api/metaCatalog.ts:40` ``/meta-catalog/entries/${id}/restore?source=${source}`` | — | — |
| `GET` | `/api/v1/meta-catalog/export` | `export_yaml`<br>`app/routers/meta_catalog.py:183` | `api/metaCatalog.ts:43` ``/meta-catalog/export${source ? `?source=${source}` : ''}`` | — | — |
| `GET` | `/api/v1/models` | `list_mdl_models`<br>`app/routers/mdl_models.py:28` | `api/models.ts:350` `'/models'` | — | `tests/integration/test_agent_endpoints.py`<br>`tests/integration/test_backends_api.py`<br>`tests/integration/test_models_api.py` |
| `POST` | `/api/v1/models` | `create_mdl_model`<br>`app/routers/mdl_models.py:133` | `api/models.ts:384` `'/models'` | — | `tests/integration/test_agent_endpoints.py`<br>`tests/integration/test_backends_api.py`<br>`tests/integration/test_models_api.py` |
| `GET` | `/api/v1/models/backends/{backend_name}` | `get_mdl_backend`<br>`app/routers/mdl_models.py:53` | `api/models.ts:354` ``/models/backends/${encodeURIComponent(key)}`` | — | `tests/integration/test_models_api.py` |
| `POST` | `/api/v1/models/sync` | `sync_mdl_models`<br>`app/routers/mdl_models.py:157` | `api/models.ts:408` `'/models/sync'` | — | `tests/integration/test_models_api.py` |
| `PUT` | `/api/v1/models/{model_id}` | `update_mdl_model`<br>`app/routers/mdl_models.py:86` | `api/models.ts:380` ``/models/${encodeURIComponent(modelId)}`` | — | `tests/integration/test_agent_endpoints.py`<br>`tests/integration/test_backends_api.py`<br>`tests/integration/test_models_api.py` |
| `GET` | `/api/v1/models/{model_id}/config-params` | `get_mdl_model_config_params`<br>`app/routers/mdl_models.py:65` | `api/models.ts:358` ``/models/${encodeURIComponent(modelId)}/config-params`` | — | `tests/integration/test_models_api.py` |
| `POST` | `/api/v1/models/{model_id}/preview` | `preview_mdl_model`<br>`app/routers/mdl_models.py:75` | `api/models.ts:401` ``/models/${encodeURIComponent(modelId)}/preview`` | — | — |
| `GET` | `/api/v1/providers` | `list_providers`<br>`app/routers/mdl_providers.py:56` | `api/models.ts:412` `'/providers'` | — | `tests/integration/test_providers_api.py` |
| `POST` | `/api/v1/providers` | `create_provider`<br>`app/routers/mdl_providers.py:78` | `api/models.ts:420` `'/providers'` | — | `tests/integration/test_providers_api.py` |
| `GET` | `/api/v1/providers/{provider_id}` | `get_provider`<br>`app/routers/mdl_providers.py:66` | `api/models.ts:416` ``/providers/${encodeURIComponent(providerId)}`` | — | `tests/integration/test_providers_api.py` |
| `PUT` | `/api/v1/providers/{provider_id}` | `update_provider`<br>`app/routers/mdl_providers.py:104` | `api/models.ts:424` ``/providers/${encodeURIComponent(providerId)}`` | — | `tests/integration/test_providers_api.py` |
| `DELETE` | `/api/v1/providers/{provider_id}` | `delete_provider`<br>`app/routers/mdl_providers.py:130` | `api/models.ts:428` ``/providers/${encodeURIComponent(providerId)}`` | — | `tests/integration/test_providers_api.py` |
| `POST` | `/api/v1/realtime/ticket` | `issue_realtime_ticket`<br>`app/routers/realtime.py:34` | `composables/useRealtimeTicket.ts:9` `'/api/v1/realtime/ticket'` | — | `tests/unit/test_realtime_ticket.py` |
| `GET` | `/api/v1/runtime/models` | `runtime_models`<br>`app/routers/runtime.py:14` | `api/runtime.ts:9` `'/runtime/models'` | — | `tests/integration/test_runtime_api.py` |
| `GET` | `/api/v1/services` | `list_mdl_services`<br>`app/routers/mdl_services.py:25` | `api/services.ts:45` `'/services'` | — | `tests/integration/test_models_api.py`<br>`tests/integration/test_pipeline_bindings_api.py`<br>`tests/integration/test_service_deployments_api.py` |
| `POST` | `/api/v1/services` | `create_mdl_service`<br>`app/routers/mdl_services.py:42` | `api/services.ts:53` `'/services'` | — | `tests/integration/test_models_api.py`<br>`tests/integration/test_pipeline_bindings_api.py`<br>`tests/integration/test_service_deployments_api.py` |
| `GET` | `/api/v1/services/deployments` | `list_service_deployments`<br>`app/routers/mdl_services.py:17` | `api/services.ts:41` `'/services/deployments'` | — | `tests/integration/test_service_deployments_api.py` |
| `GET` | `/api/v1/services/{service_id}` | `get_mdl_service`<br>`app/routers/mdl_services.py:33` | `api/services.ts:49` ``/services/${encodeURIComponent(serviceId)}`` | — | `tests/integration/test_models_api.py`<br>`tests/integration/test_pipeline_bindings_api.py`<br>`tests/integration/test_service_deployments_api.py` |
| `PUT` | `/api/v1/services/{service_id}` | `update_mdl_service`<br>`app/routers/mdl_services.py:51` | `api/services.ts:57` ``/services/${encodeURIComponent(serviceId)}`` | — | `tests/integration/test_models_api.py`<br>`tests/integration/test_pipeline_bindings_api.py`<br>`tests/integration/test_service_deployments_api.py` |
| `DELETE` | `/api/v1/services/{service_id}` | `delete_mdl_service`<br>`app/routers/mdl_services.py:61` | `api/services.ts:61` ``/services/${encodeURIComponent(serviceId)}`` | — | `tests/integration/test_models_api.py`<br>`tests/integration/test_pipeline_bindings_api.py`<br>`tests/integration/test_service_deployments_api.py` |
| `GET` | `/api/v1/status` | `get_status`<br>`app/routers/status.py:14` | `stores/console.ts:17` `'/status'` | — | `tests/integration/test_instances.py` |
| `GET` | `/api/v1/tokens/backends` | `backends`<br>`app/routers/ops_tokens.py:67` | `api/tokens.ts:78` ``/tokens/backends?window=${window}&buckets=${buckets}`` | — | `tests/integration/test_traffic_api.py` |
| `GET` | `/api/v1/tokens/distribution` | `distribution`<br>`app/routers/ops_tokens.py:39` | `api/tokens.ts:75` ``/tokens/distribution?window=${window}`` | — | — |
| `GET` | `/api/v1/tokens/egress` | `egress`<br>`app/routers/ops_tokens.py:49` | `api/tokens.ts:76` ``/tokens/egress?window=${window}`` | — | — |
| `GET` | `/api/v1/tokens/policy` | `policy`<br>`app/routers/ops_tokens.py:59` | `api/tokens.ts:77` `'/tokens/policy'` | — | — |
| `GET` | `/api/v1/tokens/summary` | `summary`<br>`app/routers/ops_tokens.py:18` | `api/tokens.ts:73` ``/tokens/summary?window=${window}`` | — | — |
| `GET` | `/api/v1/tokens/trend` | `trend`<br>`app/routers/ops_tokens.py:28` | `api/tokens.ts:74` ``/tokens/trend?window=${window}&buckets=${buckets}`` | — | — |
| `GET` | `/api/v1/tools` | `list_tool_definitions`<br>`app/routers/tool_definitions.py:24` | `api/tools.ts:60` `'/tools'` | — | `tests/integration/test_tools_api.py` |
| `POST` | `/api/v1/tools` | `create_tool_definition`<br>`app/routers/tool_definitions.py:45` | `api/tools.ts:61` `'/tools'` | — | `tests/integration/test_tools_api.py` |
| `GET` | `/api/v1/tools/{tool_id}` | `get_tool_definition`<br>`app/routers/tool_definitions.py:33` | **— 无 —** | — | `tests/integration/test_tools_api.py` |
| `PUT` | `/api/v1/tools/{tool_id}` | `update_tool_definition`<br>`app/routers/tool_definitions.py:57` | `api/tools.ts:62` ``/tools/${id}`` | — | `tests/integration/test_tools_api.py` |
| `DELETE` | `/api/v1/tools/{tool_id}` | `delete_tool_definition`<br>`app/routers/tool_definitions.py:72` | `api/tools.ts:63` ``/tools/${id}`` | — | `tests/integration/test_tools_api.py` |
| `POST` | `/api/v1/tools/{tool_id}/copy` | `copy_tool_definition`<br>`app/routers/tool_definitions.py:84` | `api/tools.ts:64` ``/tools/${id}/copy`` | — | `tests/integration/test_tools_api.py` |
| `PUT` | `/api/v1/tools/{tool_id}/enabled` | `toggle_tool_definition`<br>`app/routers/tool_definitions.py:96` | `api/tools.ts:65` ``/tools/${id}/enabled`` | — | `tests/integration/test_tools_api.py` |
| `POST` | `/api/v1/tools/{tool_id}/invoke` | `invoke_tool_definition`<br>`app/routers/tool_definitions.py:111` | `api/tools.ts:67` ``/tools/${id}/invoke`` | — | `tests/integration/test_tools_api.py` |
| `GET` | `/api/v1/voices` | `list_bas_voices`<br>`app/routers/bas_voices.py:58` | `api/voices.ts:16` `'/voices'` | — | `tests/integration/test_voices.py`<br>`tests/unit/test_voice_service.py` |
| `POST` | `/api/v1/voices` | `create_bas_voice`<br>`app/routers/bas_voices.py:76` | `api/voices.ts:39` `'/voices'` | — | `tests/integration/test_voices.py`<br>`tests/unit/test_voice_service.py` |
| `GET` | `/api/v1/voices/backends` | `list_backends`<br>`app/routers/bas_voices.py:43` | `api/voices.ts:20` `'/voices/backends'` | — | — |
| `GET` | `/api/v1/voices/models` | `list_voice_models`<br>`app/routers/bas_voices.py:49` | `api/voices.ts:102` `'/voices/models'` | — | `tests/integration/test_voices.py` |
| `GET` | `/api/v1/voices/{voice_id}` | `get_bas_voice`<br>`app/routers/bas_voices.py:132` | `api/voices.ts:24` ``/voices/${id}`` | — | `tests/integration/test_voices.py`<br>`tests/unit/test_voice_service.py` |
| `PATCH` | `/api/v1/voices/{voice_id}` | `update_bas_voice`<br>`app/routers/bas_voices.py:207` | `api/voices.ts:54` ``/voices/${id}`` | — | `tests/integration/test_voices.py`<br>`tests/unit/test_voice_service.py` |
| `DELETE` | `/api/v1/voices/{voice_id}` | `delete_bas_voice`<br>`app/routers/bas_voices.py:273` | `api/voices.ts:77` ``/voices/${id}`` | — | `tests/integration/test_voices.py`<br>`tests/unit/test_voice_service.py` |
| `GET` | `/api/v1/voices/{voice_id}/audio` | `get_bas_voice_audio`<br>`app/routers/bas_voices.py:138` | **— 无 —** | — | `tests/integration/test_voices.py` |
| `POST` | `/api/v1/voices/{voice_id}/bind` | `bind_bas_voice`<br>`app/routers/bas_voices.py:255` | `api/voices.ts:65` ``/voices/${id}/bind`` | — | `tests/integration/test_voices.py` |
| `POST` | `/api/v1/voices/{voice_id}/duplicate` | `duplicate_bas_voice`<br>`app/routers/bas_voices.py:196` | `api/voices.ts:73` ``/voices/${id}/duplicate`` | — | — |
| `GET` | `/api/v1/voices/{voice_id}/preview` | `get_bas_voice_preview`<br>`app/routers/bas_voices.py:172` | **— 无 —** | — | `tests/integration/test_voices.py` |
| `POST` | `/api/v1/voices/{voice_id}/retry` | `retry_bas_voice`<br>`app/routers/bas_voices.py:280` | `api/voices.ts:82` ``/voices/${id}/retry`` | — | — |
| `POST` | `/v1/audio/embeddings` | `embeddings`<br>`app/routers/audio_proxy.py:29` | **— 无 —** | — | `tests/integration/test_audio_proxy.py`<br>`tests/unit/test_capability_probe.py`<br>`tests/unit/test_seed_service.py` |
| `GET` | `/v1/audio/embeddings/capability` | `embeddings_capability`<br>`app/routers/audio_proxy.py:34` | **— 无 —** | — | `tests/integration/test_audio_proxy.py`<br>`tests/unit/test_capability_probe.py` |
| `POST` | `/v1/audio/emotion` | `emotion`<br>`app/routers/audio_proxy.py:39` | **— 无 —** | — | `tests/unit/test_capability_probe.py`<br>`tests/unit/test_seed_service.py` |
| `GET` | `/v1/audio/emotion/health` | `emotion_health`<br>`app/routers/audio_proxy.py:44` | **— 无 —** | — | `tests/unit/test_capability_probe.py` |
| `POST` | `/v1/audio/speech` | `speech`<br>`app/routers/audio_proxy.py:24` | **— 无 —** | — | `tests/integration/test_audio_proxy.py`<br>`tests/unit/test_seed_service.py` |
| `POST` | `/v1/audio/transcriptions` | `transcriptions`<br>`app/routers/audio_proxy.py:19` | **— 无 —** | — | `tests/integration/test_audio_proxy.py`<br>`tests/unit/test_seed_service.py` |
| `POST` | `/v1/realtime/calls` | `realtime_calls`<br>`app/routers/realtime.py:359` | **— 无 —** | — | `tests/demo/test_calls_api.py`<br>`tests/integration/test_calls_proxy.py`<br>`tests/integration/test_realtime_proxy.py` |

</details>


## 重点候选：前端 / Agent / 测试均无静态引用的端点（清理核查起点）

> 仅静态线索：删除前必须确认外部系统调用与网关访问日志。Agent 专属端点（`/agent/*`）由仓内 `src/speech_to_speech/agent/client.py` 或部署侧 Agent 调用，即使无前端/测试也不得按死代码删除。

| 方法 | 路径 | Handler | 位置 | 模块 |
|---|---|---|---|---|
| `POST` | `/api/v1/instances/{instance_id}/probe` | `probe` | `app/routers/bas_instances.py:183` | `app.routers.bas_instances` |
| `POST` | `/api/v1/lb/rules` | `create_ops_lb_rule` | `app/routers/ops_lb.py:35` | `app.routers.ops_lb` |
| `PUT` | `/api/v1/lb/rules/{rule_id}` | `update_ops_lb_rule` | `app/routers/ops_lb.py:49` | `app.routers.ops_lb` |
| `DELETE` | `/api/v1/lb/rules/{rule_id}` | `delete_ops_lb_rule` | `app/routers/ops_lb.py:65` | `app.routers.ops_lb` |

## 前端调用但未匹配后端路由（5，动态拼接/死调用/反代路径）

- `POST `/instances/${id}/${action}`` — `api/instances.ts:20`
- `GET '/voice-sessions'` — `api/voiceSessions.ts:68`
- `GET `/voice-sessions/${id}`` — `api/voiceSessions.ts:72`
- `DELETE `/voice-sessions/${id}`` — `api/voiceSessions.ts:82`
- `FETCH `${this.options.sessionUrl.replace(/\/session$/, '')}/queue/${encodeURIComponent(this.queueId)}`` — `features/voice/transport/s2s-client.ts:268`

## 仓内 Agent 调用但无控制台路由（1，契约漂移/废弃方法）

- `POST /api/v1/agent/pipeline/events` — `src/speech_to_speech/agent/client.py:166`

## 孤儿视图：无任何非测试源码引用的 `views/*.vue`（2）

> 路由表 `router/index.ts` 与导航均为显式 import，无 `import.meta.glob` 自动装载。

- `views/InstanceTrendsView.vue`
- `views/RecordingsView.vue`