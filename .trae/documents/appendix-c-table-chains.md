# 附录 C · 表 → ORM → 仓储/服务 → 路由 → 前端 全链路矩阵

> 由表名/ORM 类名静态反查生成；同一文件可命中多个 token。迁移列列出引用该表的 alembic 版本文件（含建表/删表/数据迁移）。


## 总览

| 表 | ORM 类 | ORM 文件 | 仓储文件 | 服务文件 | 路由文件 | 前端文件 | 迁移文件 |
|---|---|---|---|---|---|---|---|
| `cfg_agent_config_version` | `CfgAgentConfigVersion` | 是 | 0 | 4 | 0 | 0 | 2 |
| `cfg_config` | `CfgConfig` | 是 | 1 | 0 | 1 | 0 | 2 |
| `cfg_front_setting` | `CfgFrontSetting` | 是 | 1 | 0 | 1 | 1 | 2 |
| `cfg_machine_draft` | `CfgMachineDraft` | 是 | 1 | 3 | 0 | 0 | 1 |
| `cfg_machine_value` | `CfgMachineValue` | 是 | 2 | 4 | 0 | 0 | 2 |
| `cfg_profile_doc` | `CfgProfileDoc` | 是 | 0 | 3 | 1 | 1 | 1 |
| `cfg_template` | `CfgTemplate` | 是 | 1 | 2 | 1 | 1 | 1 |
| `pipe_draft` | `PipeDraft` | 是 | 1 | 3 | 0 | 0 | 2 |
| `pipe_engine_snapshot` | `PipeEngineSnapshot` | 是 | 0 | 4 | 1 | 2 | 1 |
| `pipe_pipeline` | `PipePipeline` | 是 | 2 | 8 | 2 | 2 | 3 |
| `pipe_pipeline_model` | `PipePipelineModel` | 是 | 0 | 5 | 0 | 0 | 3 |
| `pipe_pipeline_service` | `PipePipelineService` | 是 | 0 | 3 | 1 | 2 | 1 |
| `pipe_turn_event` | `PipeTurnEvent` | 是 | 1 | 1 | 0 | 0 | 1 |
| `bas_instance` | `BasInstance` | 是 | 2 | 7 | 2 | 4 | 1 |
| `param_draft` | `ParamDraft` | 是 | 2 | 0 | 0 | 0 | 2 |

## `cfg_agent_config_version`

- ORM：`CfgAgentConfigVersion` @ `app/models/cfg_machine_config.py`
- 仓储：—
- 服务：`app/services/agent_config_service.py`, `app/services/bas_machine_service.py`, `app/services/cfg_machine_config_service.py`, `app/services/machine_relation_service.py`
- 路由：—
- 其他后端引用：—
- 前端文件：—
- 迁移（2）：`0030_normalize_schema.py`, `0052_profile_doc_and_env_text.py`

## `cfg_config`

- ORM：`CfgConfig` @ `app/models/cfg_config.py`
- 仓储：`app/repositories/cfg_config_repository.py`
- 服务：—
- 路由：`app/routers/cfg_config.py`
- 其他后端引用：`app/core/router_registry.py`
- 前端文件：—
- 迁移（2）：`0030_normalize_schema.py`, `0041_drop_unused_config_columns.py`

## `cfg_front_setting`

- ORM：`CfgFrontSetting` @ `app/models/cfg_front_setting.py`
- 仓储：`app/repositories/cfg_front_setting_repository.py`
- 服务：—
- 路由：`app/routers/cfg_front_settings.py`
- 其他后端引用：—
- 前端文件：`console/frontend/src/api/settings.ts`
- 迁移（2）：`0030_normalize_schema.py`, `0041_drop_unused_config_columns.py`

<details><summary>该表关联路由的前端调用（展开）</summary>

| 端点 | 前端调用点 |
|---|---|
| `GET` `/api/v1/settings/front` | `api/settings.ts:61` `'/settings/front'` |
| `PUT` `/api/v1/settings/front` | `api/settings.ts:63` `'/settings/front'` |
| `POST` `/api/v1/settings/front/reset` | `api/settings.ts:64` `'/settings/front/reset'` |

</details>

## `cfg_machine_draft`

- ORM：`CfgMachineDraft` @ `app/models/cfg_machine_config.py`
- 仓储：`app/repositories/bas_machine_repository.py`
- 服务：`app/services/agent_config_service.py`, `app/services/cfg_machine_config_service.py`, `app/services/machine_relation_service.py`
- 路由：—
- 其他后端引用：—
- 前端文件：—
- 迁移（1）：`0030_normalize_schema.py`

## `cfg_machine_value`

- ORM：`CfgMachineValue` @ `app/models/cfg_machine_config.py`
- 仓储：`app/repositories/bas_machine_repository.py`, `app/repositories/cfg_machine_config_repository.py`
- 服务：`app/services/agent_config_service.py`, `app/services/cfg_machine_config_service.py`, `app/services/deploy_agent_sync_service.py`, `app/services/machine_relation_service.py`
- 路由：—
- 其他后端引用：—
- 前端文件：—
- 迁移（2）：`0030_normalize_schema.py`, `0041_drop_unused_config_columns.py`

## `cfg_profile_doc`

- ORM：`CfgProfileDoc` @ `app/models/cfg_profile_doc.py`
- 仓储：—
- 服务：`app/services/agent_config_service.py`, `app/services/publish_flow_service.py`, `app/services/renderer_service.py`
- 路由：`app/routers/cfg_profiles.py`
- 其他后端引用：—
- 前端文件：`console/frontend/src/api/profiles.ts`
- 迁移（1）：`0052_profile_doc_and_env_text.py`

<details><summary>该表关联路由的前端调用（展开）</summary>

| 端点 | 前端调用点 |
|---|---|
| `GET` `/api/v1/profiles/{profile}/draft` | `api/profiles.ts:12` ``/profiles/${profile}/draft`` |
| `POST` `/api/v1/profiles/{profile}/draft` | `api/profiles.ts:19` ``/profiles/${profile}/draft`` |
| `DELETE` `/api/v1/profiles/{profile}/draft` | `api/profiles.ts:22` ``/profiles/${profile}/draft`` |
| `GET` `/api/v1/profiles/{profile}/audit` | `api/profiles.ts:37` ``/profiles/${profile}/audit`` |

</details>

## `cfg_template`

- ORM：`CfgTemplate` @ `app/models/cfg_template.py`
- 仓储：`app/repositories/cfg_template_repository.py`
- 服务：`app/services/cfg_template_service.py`, `app/services/seed_service.py`
- 路由：`app/routers/cfg_templates.py`
- 其他后端引用：—
- 前端文件：`console/frontend/src/api/templates.ts`
- 迁移（1）：`0030_normalize_schema.py`

<details><summary>该表关联路由的前端调用（展开）</summary>

| 端点 | 前端调用点 |
|---|---|
| `GET` `/api/v1/templates` | `api/templates.ts:50` `'/templates'` |
| `GET` `/api/v1/templates/{template_id}` | `api/templates.ts:51` ``/templates/${id}`` |
| `POST` `/api/v1/templates` | `api/templates.ts:52` `'/templates'` |
| `PUT` `/api/v1/templates/{template_id}` | `api/templates.ts:53` ``/templates/${id}`` |
| `DELETE` `/api/v1/templates/{template_id}` | `api/templates.ts:54` ``/templates/${id}`` |

</details>

## `pipe_draft`

- ORM：`PipeDraft` @ `app/models/pipe_draft.py`
- 仓储：`app/repositories/pipe_draft_repository.py`
- 服务：`app/services/bas_voice_service.py`, `app/services/pipe_document_service.py`, `app/services/seed_service.py`
- 路由：—
- 其他后端引用：—
- 前端文件：—
- 迁移（2）：`0030_normalize_schema.py`, `0036_pipe_pipeline_and_version_source.py`

## `pipe_engine_snapshot`

- ORM：`PipeEngineSnapshot` @ `app/models/pipe_engine_snapshot.py`
- 仓储：—
- 服务：`app/services/deploy_agent_sync_service.py`, `app/services/machine_pipeline_overview_service.py`, `app/services/machine_relation_service.py`, `app/services/pipe_agent_sync_service.py`
- 路由：`app/routers/bas_machines.py`
- 其他后端引用：—
- 前端文件：`console/frontend/src/api/machineConfig.ts`, `console/frontend/src/api/machines.ts`
- 迁移（1）：`0030_normalize_schema.py`

<details><summary>该表关联路由的前端调用（展开）</summary>

| 端点 | 前端调用点 |
|---|---|
| `GET` `/api/v1/machines/pipeline-overview` | `api/machines.ts:102` `'/machines/pipeline-overview'` |
| `GET` `/api/v1/machines/{machine_id}/pipeline-overview` | `api/machines.ts:105` ``/machines/${encodeURIComponent(machineId)}/pipeline-overview`` |
| `GET` `/api/v1/machines/relation` | `api/machines.ts:109` `'/machines/relation'` |
| `GET` `/api/v1/machines/{machine_id}/relation` | `api/machines.ts:115` ``/machines/${encodeURIComponent(machineId)}/relation`` |
| `GET` `/api/v1/machines` | `api/machines.ts:128` `'/machines'` |
| `GET` `/api/v1/machines/{machine_id}` | `api/machines.ts:131` ``/machines/${id}`` |
| `POST` `/api/v1/machines` | `api/machines.ts:144` `'/machines'` |
| `PUT` `/api/v1/machines/{machine_id}` | `api/machines.ts:147` ``/machines/${id}`` |
| `DELETE` `/api/v1/machines/{machine_id}` | `api/machines.ts:149` ``/machines/${id}`` |
| `GET` `/api/v1/machines/{machine_id}/workloads` | `api/machines.ts:166` ``/machines/${id}/workloads`` |
| `PUT` `/api/v1/machines/{machine_id}/workloads` | `api/machines.ts:169` ``/machines/${id}/workloads`` |
| `GET` `/api/v1/machines/{machine_id}/config` | `api/machineConfig.ts:178` ``/machines/${machineId}/config`` |
| `GET` `/api/v1/machines/{machine_id}/drift` | `api/machineConfig.ts:179` ``/machines/${machineId}/drift`` |
| `GET` `/api/v1/machines/{machine_id}/draft` | `api/machineConfig.ts:180` ``/machines/${machineId}/draft`` |
| `PUT` `/api/v1/machines/{machine_id}/draft` | `api/machineConfig.ts:182` ``/machines/${machineId}/draft`` |
| `DELETE` `/api/v1/machines/{machine_id}/draft` | `api/machineConfig.ts:183` ``/machines/${machineId}/draft`` |
| `POST` `/api/v1/machines/{machine_id}/deploy` | `api/machineConfig.ts:185` ``/machines/${machineId}/deploy`` |
| `POST` `/api/v1/machines/{machine_id}/commands` | `api/machineConfig.ts:199` ``/machines/${machineId}/commands``; `api/machineConfig.ts:204` ``/machines/${machineId}/commands`` |
| `GET` `/api/v1/machines/{machine_id}/commands` | `api/machineConfig.ts:201` ``/machines/${machineId}/commands``; `api/machines.ts:160` ``/machines/${machineId}/commands`` |
| `POST` `/api/v1/machines/register-test` | `api/machines.ts:176` `'/machines/register-test'` |
| `POST` `/api/v1/machines/{machine_id}/test` | `api/machines.ts:182` ``/machines/${machineId}/test`` |
| `POST` `/api/v1/machines/{machine_id}/pipelines/{instance_id}/pull` | `api/machineConfig.ts:187` ``/machines/${machineId}/pipelines/${instanceId}/pull`` |
| `POST` `/api/v1/machines/{machine_id}/agent-sync` | `api/machineConfig.ts:190` ``/machines/${machineId}/agent-sync?timeoutSec=${timeoutSec}`` |
| `GET` `/api/v1/machines/{machine_id}/agent-sync/latest` | `api/machineConfig.ts:194` ``/machines/${machineId}/agent-sync/latest`` |
| `GET` `/api/v1/machines/{machine_id}/agent-sync/progress` | `api/machineConfig.ts:196` ``/machines/${machineId}/agent-sync/progress`` |

</details>

## `pipe_pipeline`

- ORM：`PipePipeline` @ `app/models/pipe_pipeline.py`
- 仓储：`app/repositories/draft_repository.py`, `app/repositories/pipe_draft_repository.py`
- 服务：`app/services/agent_config_service.py`, `app/services/bas_voice_service.py`, `app/services/machine_pipeline_overview_service.py`, `app/services/machine_relation_service.py`, `app/services/pipe_binding_service.py`, `app/services/pipe_pipeline_service.py`, `app/services/pipe_template_service.py`, `app/services/seed_service.py`
- 路由：`app/routers/pipe_pipeline.py`, `app/routers/pipe_templates.py`
- 其他后端引用：`app/core/router_registry.py`
- 前端文件：`console/frontend/src/features/pipeline/api/pipeline.ts`, `console/frontend/src/features/pipeline/api/pipelineManage.ts`
- 迁移（3）：`0036_pipe_pipeline_and_version_source.py`, `0037_pipe_pipeline_updated_by.py`, `0040_pipe_bindings.py`

<details><summary>该表关联路由的前端调用（展开）</summary>

| 端点 | 前端调用点 |
|---|---|
| `GET` `/api/v1/pipeline/catalog` | `features/pipeline/api/pipeline.ts:29` `'/pipeline/catalog'` |
| `GET` `/api/v1/pipeline/events/archive` | `features/pipeline/api/pipeline.ts:71` ``/pipeline/events/archive?${params.toString()}`` |
| `POST` `/api/v1/pipeline/events/replay-step` | `features/pipeline/api/pipeline.ts:80` `'/pipeline/events/replay-step'` |
| `POST` `/api/v1/pipeline/draft/merge-param` | `features/pipeline/api/pipeline.ts:45` `'/pipeline/draft/merge-param'` |
| `GET` `/api/v1/pipeline/pipelines` | `features/pipeline/api/pipelineManage.ts:171` `'/pipeline/pipelines'` |
| `GET` `/api/v1/pipeline/pipelines/{pipeline_id}` | `features/pipeline/api/pipelineManage.ts:174` ``/pipeline/pipelines/${id}`` |
| `POST` `/api/v1/pipeline/pipelines/{pipeline_id}/save-as-template` | `features/pipeline/api/pipelineManage.ts:177` ``/pipeline/pipelines/${id}/save-as-template`` |
| `GET` `/api/v1/pipeline/{profile}/draft` | `features/pipeline/api/pipeline.ts:35` `draft(profile)` |
| `PUT` `/api/v1/pipeline/{profile}/draft` | `features/pipeline/api/pipeline.ts:38` `draft(profile)` |
| `POST` `/api/v1/pipeline/{profile}/draft/discard` | `features/pipeline/api/pipeline.ts:41` ``${draft(profile)}/discard`` |
| `POST` `/api/v1/pipeline/{profile}/validate` | `features/pipeline/api/pipeline.ts:49` ``/pipeline/${encodeURIComponent(profile)}/validate`` |
| `POST` `/api/v1/pipeline/{profile}/upgrade/preview` | `features/pipeline/api/pipeline.ts:52` ``/pipeline/${encodeURIComponent(profile)}/upgrade/preview`` |
| `GET` `/api/v1/pipeline/{profile}/graph` | `features/pipeline/api/pipeline.ts:32` ``/pipeline/${encodeURIComponent(profile)}/graph`` |
| `GET` `/api/v1/pipeline/templates` | `features/pipeline/api/pipelineManage.ts:180` `'/pipeline/templates'` |
| `POST` `/api/v1/pipeline/templates/validate` | `features/pipeline/api/pipelineManage.ts:194` `'/pipeline/templates/validate'` |
| `GET` `/api/v1/pipeline/templates/{template_id}` | `features/pipeline/api/pipelineManage.ts:182` ``/pipeline/templates/${id}`` |
| `POST` `/api/v1/pipeline/templates` | `features/pipeline/api/pipelineManage.ts:185` `'/pipeline/templates'` |
| `PUT` `/api/v1/pipeline/templates/{template_id}` | `features/pipeline/api/pipelineManage.ts:188` ``/pipeline/templates/${id}`` |
| `POST` `/api/v1/pipeline/templates/{template_id}/apply-draft` | `features/pipeline/api/pipelineManage.ts:197` ``/pipeline/templates/${id}/apply-draft`` |
| `GET` `/api/v1/pipeline/templates/{template_id}/bindings` | `features/pipeline/api/pipelineManage.ts:201` ``/pipeline/templates/${id}/bindings`` |
| `PUT` `/api/v1/pipeline/templates/{template_id}/bindings/models/{block_id}` | `features/pipeline/api/pipelineManage.ts:208` ``/pipeline/templates/${id}/bindings/models/${encodeURIComponent(blockId)}`` |
| `PUT` `/api/v1/pipeline/templates/{template_id}/bindings/services/{target}` | `features/pipeline/api/pipelineManage.ts:215` ``/pipeline/templates/${id}/bindings/services/${encodeURIComponent(target)}`` |
| `POST` `/api/v1/pipeline/templates/{template_id}/bindings/apply-recommended` | `features/pipeline/api/pipelineManage.ts:218` ``/pipeline/templates/${id}/bindings/apply-recommended`` |
| `DELETE` `/api/v1/pipeline/templates/{template_id}` | `features/pipeline/api/pipelineManage.ts:191` ``/pipeline/templates/${id}`` |

</details>

## `pipe_pipeline_model`

- ORM：`PipePipelineModel` @ `app/models/pipe_binding.py`
- 仓储：—
- 服务：`app/services/agent_config_service.py`, `app/services/pipe_binding_service.py`, `app/services/pipe_model_status_service.py`, `app/services/pipe_template_service.py`, `app/services/seed_service.py`
- 路由：—
- 其他后端引用：—
- 前端文件：—
- 迁移（3）：`0040_pipe_bindings.py`, `0048_pipe_model_status.py`, `0054_model_capability_metadata.py`

## `pipe_pipeline_service`

- ORM：`PipePipelineService` @ `app/models/pipe_binding.py`
- 仓储：—
- 服务：`app/services/pipe_binding_service.py`, `app/services/pipe_template_service.py`, `app/services/seed_service.py`
- 路由：`app/routers/pipe_pipeline.py`
- 其他后端引用：—
- 前端文件：`console/frontend/src/features/pipeline/api/pipeline.ts`, `console/frontend/src/features/pipeline/api/pipelineManage.ts`
- 迁移（1）：`0040_pipe_bindings.py`

<details><summary>该表关联路由的前端调用（展开）</summary>

| 端点 | 前端调用点 |
|---|---|
| `GET` `/api/v1/pipeline/catalog` | `features/pipeline/api/pipeline.ts:29` `'/pipeline/catalog'` |
| `GET` `/api/v1/pipeline/events/archive` | `features/pipeline/api/pipeline.ts:71` ``/pipeline/events/archive?${params.toString()}`` |
| `POST` `/api/v1/pipeline/events/replay-step` | `features/pipeline/api/pipeline.ts:80` `'/pipeline/events/replay-step'` |
| `POST` `/api/v1/pipeline/draft/merge-param` | `features/pipeline/api/pipeline.ts:45` `'/pipeline/draft/merge-param'` |
| `GET` `/api/v1/pipeline/pipelines` | `features/pipeline/api/pipelineManage.ts:171` `'/pipeline/pipelines'` |
| `GET` `/api/v1/pipeline/pipelines/{pipeline_id}` | `features/pipeline/api/pipelineManage.ts:174` ``/pipeline/pipelines/${id}`` |
| `POST` `/api/v1/pipeline/pipelines/{pipeline_id}/save-as-template` | `features/pipeline/api/pipelineManage.ts:177` ``/pipeline/pipelines/${id}/save-as-template`` |
| `GET` `/api/v1/pipeline/{profile}/draft` | `features/pipeline/api/pipeline.ts:35` `draft(profile)` |
| `PUT` `/api/v1/pipeline/{profile}/draft` | `features/pipeline/api/pipeline.ts:38` `draft(profile)` |
| `POST` `/api/v1/pipeline/{profile}/draft/discard` | `features/pipeline/api/pipeline.ts:41` ``${draft(profile)}/discard`` |
| `POST` `/api/v1/pipeline/{profile}/validate` | `features/pipeline/api/pipeline.ts:49` ``/pipeline/${encodeURIComponent(profile)}/validate`` |
| `POST` `/api/v1/pipeline/{profile}/upgrade/preview` | `features/pipeline/api/pipeline.ts:52` ``/pipeline/${encodeURIComponent(profile)}/upgrade/preview`` |
| `GET` `/api/v1/pipeline/{profile}/graph` | `features/pipeline/api/pipeline.ts:32` ``/pipeline/${encodeURIComponent(profile)}/graph`` |

</details>

## `pipe_turn_event`

- ORM：`PipeTurnEvent` @ `app/models/pipe_turn_event.py`
- 仓储：`app/repositories/pipe_turn_event_repository.py`
- 服务：`app/services/pipe_metrics_service.py`
- 路由：—
- 其他后端引用：—
- 前端文件：—
- 迁移（1）：`0030_normalize_schema.py`

## `bas_instance`

- ORM：`BasInstance` @ `app/models/bas_instance.py`
- 仓储：`app/repositories/bas_instance_repository.py`, `app/repositories/ops_instance_metric_repository.py`
- 服务：`app/services/bas_machine_service.py`, `app/services/hot_update_service.py`, `app/services/machine_relation_service.py`, `app/services/ops_agent_registry_service.py`, `app/services/ops_token_analytics_service.py`, `app/services/pipe_agent_sync_service.py`, `app/services/routing_service.py`
- 路由：`app/routers/bas_instances.py`, `app/routers/bas_machines.py`
- 其他后端引用：—
- 前端文件：`console/frontend/src/api/instances.ts`, `console/frontend/src/api/machineConfig.ts`, `console/frontend/src/api/machines.ts`, `console/frontend/src/views/OverviewView.vue`
- 迁移（1）：`0030_normalize_schema.py`

<details><summary>该表关联路由的前端调用（展开）</summary>

| 端点 | 前端调用点 |
|---|---|
| `GET` `/api/v1/instances` | `api/instances.ts:5` `'/instances'`; `views/OverviewView.vue:123` `'/instances'` |
| `GET` `/api/v1/instances/{instance_id}` | `api/instances.ts:8` ``/instances/${id}`` |
| `GET` `/api/v1/instances/{instance_id}/metrics` | `api/instances.ts:14` ``/instances/${id}/metrics`` |
| `GET` `/api/v1/machines/pipeline-overview` | `api/machines.ts:102` `'/machines/pipeline-overview'` |
| `GET` `/api/v1/machines/{machine_id}/pipeline-overview` | `api/machines.ts:105` ``/machines/${encodeURIComponent(machineId)}/pipeline-overview`` |
| `GET` `/api/v1/machines/relation` | `api/machines.ts:109` `'/machines/relation'` |
| `GET` `/api/v1/machines/{machine_id}/relation` | `api/machines.ts:115` ``/machines/${encodeURIComponent(machineId)}/relation`` |
| `GET` `/api/v1/machines` | `api/machines.ts:128` `'/machines'` |
| `GET` `/api/v1/machines/{machine_id}` | `api/machines.ts:131` ``/machines/${id}`` |
| `POST` `/api/v1/machines` | `api/machines.ts:144` `'/machines'` |
| `PUT` `/api/v1/machines/{machine_id}` | `api/machines.ts:147` ``/machines/${id}`` |
| `DELETE` `/api/v1/machines/{machine_id}` | `api/machines.ts:149` ``/machines/${id}`` |
| `GET` `/api/v1/machines/{machine_id}/workloads` | `api/machines.ts:166` ``/machines/${id}/workloads`` |
| `PUT` `/api/v1/machines/{machine_id}/workloads` | `api/machines.ts:169` ``/machines/${id}/workloads`` |
| `GET` `/api/v1/machines/{machine_id}/config` | `api/machineConfig.ts:178` ``/machines/${machineId}/config`` |
| `GET` `/api/v1/machines/{machine_id}/drift` | `api/machineConfig.ts:179` ``/machines/${machineId}/drift`` |
| `GET` `/api/v1/machines/{machine_id}/draft` | `api/machineConfig.ts:180` ``/machines/${machineId}/draft`` |
| `PUT` `/api/v1/machines/{machine_id}/draft` | `api/machineConfig.ts:182` ``/machines/${machineId}/draft`` |
| `DELETE` `/api/v1/machines/{machine_id}/draft` | `api/machineConfig.ts:183` ``/machines/${machineId}/draft`` |
| `POST` `/api/v1/machines/{machine_id}/deploy` | `api/machineConfig.ts:185` ``/machines/${machineId}/deploy`` |
| `POST` `/api/v1/machines/{machine_id}/commands` | `api/machineConfig.ts:199` ``/machines/${machineId}/commands``; `api/machineConfig.ts:204` ``/machines/${machineId}/commands`` |
| `GET` `/api/v1/machines/{machine_id}/commands` | `api/machineConfig.ts:201` ``/machines/${machineId}/commands``; `api/machines.ts:160` ``/machines/${machineId}/commands`` |
| `POST` `/api/v1/machines/register-test` | `api/machines.ts:176` `'/machines/register-test'` |
| `POST` `/api/v1/machines/{machine_id}/test` | `api/machines.ts:182` ``/machines/${machineId}/test`` |
| `POST` `/api/v1/machines/{machine_id}/pipelines/{instance_id}/pull` | `api/machineConfig.ts:187` ``/machines/${machineId}/pipelines/${instanceId}/pull`` |
| `POST` `/api/v1/machines/{machine_id}/agent-sync` | `api/machineConfig.ts:190` ``/machines/${machineId}/agent-sync?timeoutSec=${timeoutSec}`` |
| `GET` `/api/v1/machines/{machine_id}/agent-sync/latest` | `api/machineConfig.ts:194` ``/machines/${machineId}/agent-sync/latest`` |
| `GET` `/api/v1/machines/{machine_id}/agent-sync/progress` | `api/machineConfig.ts:196` ``/machines/${machineId}/agent-sync/progress`` |

</details>

## `param_draft`

- ORM：`ParamDraft` @ `app/models/param_draft.py`
- 仓储：`app/repositories/draft_repository.py`, `app/repositories/pipe_draft_repository.py`
- 服务：—
- 路由：—
- 其他后端引用：—
- 前端文件：—
- 迁移（2）：`0001_initial.py`, `0030_normalize_schema.py`