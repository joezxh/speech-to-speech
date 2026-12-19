# Console 数据模型关系总索引

> 口径日期：2026-12-17  
> 事实来源：`console/backend/app/schemas/*.py`（API DTO）、`console/backend/app/models/*.py`（ORM 实体）、`console/backend/alembic`（迁移）、`console/backend/app/services/*.py`（关联逻辑）、`src/speech_to_speech/*`（引擎实现）。  
> 本文档是 `docs/scene` 下数据关系文档的总入口；具体链路见文末索引。

## 1. 结论先行

1. **`app/schemas` 不是数据库实体定义**：它是 FastAPI 的请求/响应 DTO，字段多为 camelCase，且只覆盖接口需要的子集；真实表结构、主外键、唯一约束和删除策略以 `app/models` 与 Alembic 迁移为准。
2. **核心数据关系分三条链路**：
   - 集群层级链路：`bas_cluster → bas_machine → profile → pipe_pipeline → blocks/models/services → 参数值`；
   - 元数据链路：`mdl_provider / mdl_backend → mdl_card → 模型参数元数据`，以及 `mdl_service → 服务参数元数据`、全局参数元数据；
   - 模板链路：`pipe_pipeline(is_template) → 全局参数 / pipe_pipeline_model → 模型参数 / pipe_pipeline_service → 服务参数`。
3. **数据库真实 FK 与业务软关联并存**：集群/机器/实例/绑定表/下发快照有明确 FK；`profile`、`block_id`、`target`、`template_id`、`param_key`、`backend_name` 与目录的对应关系大量依赖业务层校验。
4. **最大的结构性风险是“双源”**：
   - 编辑/模板文档 `pipe_pipeline.document` 与机器渲染基底 `cfg_profile_doc.document` 当前没有自动同步；
   - 模型参数元数据同时存在于 `mdl_backend.param_schema` 与 `meta_catalog_entry`；
   - 模板模型参数同时存在于 `pipe_pipeline.document.blocks.<id>.settings` 与 `pipe_pipeline_model.params`。
5. **最大的扩展性缺口是“服务/全局参数元数据未入表”**：`SERVICE_PRESETS` 与 `GLOBALS` 硬编码在 `pipe_binding_service.py`，无法随引擎 arguments 或新服务类型自然扩展。

## 2. 全量 `app/schemas` 文件清单（26 个）

| 文件 | 主要 DTO | 对应 ORM / 用途 | 分类 |
|---|---|---|---|
| `schemas/auth.py` | `LoginRequest`、`RefreshRequest` | `bas_user` | 外围/认证 |
| `schemas/bas_cluster.py` | `BasClusterCreate`、`BasClusterUpdate` | `bas_cluster` | 核心链路一 |
| `schemas/bas_instance.py` | `BasInstanceCreate`、`BasInstanceBinding`、`BasHangupRequest` | `bas_instance`、`ops_instance_*` | 核心链路一 |
| `schemas/bas_machine.py` | `BasWorkloadsPut`、`BasMachineDraftPut`、`BasMachineDeployIn`、`OpsMachineCommandIn`、`BasMachineTestIn` | `bas_machine`、`ops_workload`、`cfg_machine_draft`、`ops_machine_command` | 核心链路一 |
| `schemas/bas_voice.py` | `BasVoiceDuplicateRequest`、`BasVoiceBindRequest` | `bas_voice` | 外围/音色 |
| `schemas/cb_callback.py` | `CbTargetCreate/Update/Out`、`CbBatchRequest`、`CbDeliveryLogOut` | `cb_target`、`cb_delivery_log` | 外围/回调 |
| `schemas/cfg_config.py` | `CfgConfigUpdateRequest` | `cfg_config` | 外围/控制台配置 |
| `schemas/cfg_draft.py` | `CfgDraftPatchRequest` | `pipe_pipeline.patch`（profile 行） | 核心链路一 |
| `schemas/cfg_front_setting.py` | `CfgFrontSettingsUpdate` | `cfg_front_setting` | 外围/前台设置 |
| `schemas/cfg_template.py` | `CfgTemplateFieldIn`、`CfgTemplateCreate/Update` | `cfg_template` | 核心链路三（参数模板） |
| `schemas/common.py` | `ApiResponse`、`PageData` | 通用响应封装 | 通用 |
| `schemas/logs.py` | `LogLine`、`LogPage`、`AnalyzeRequest` 等 | 日志读取/分析（无独立核心表） | 外围/日志 |
| `schemas/mdl_backend.py` | `MdlBackendCreate/Update` | `mdl_backend` | 核心链路二 |
| `schemas/mdl_model.py` | `MdlCardCreate/Update`、`MdlSyncIn`、`OpsAgentModelCardsIn`、`OpsAgentModelDeploymentsIn` | `mdl_card`、`mdl_deployment`、`pipe_engine_snapshot` | 核心链路二 |
| `schemas/mdl_provider.py` | `ProviderBase/Create/Update/Read/Masked`、`ModelCardWithProvider` | `mdl_provider`、`mdl_card` 联查投影 | 核心链路二 |
| `schemas/mdl_service.py` | `MdlServiceCreate/Update` | `mdl_service` | 核心链路二/三 |
| `schemas/meta_catalog.py` | `ParametersEntryRequest`、`ConsoleEntryRequest`、`MetaCatalogListQuery` | `meta_catalog_entry`、`meta_catalog_console_entry` | 核心链路二 |
| `schemas/ops_agent.py` | `OpsAgentMachineIdentity`、`HeartbeatIn`、`OpsAgentConfigReportIn`、`OpsAgentPipelineReportIn` 等 | `bas_machine`、`cfg_machine_value`、`pipe_engine_snapshot` | 核心链路一/外围 |
| `schemas/ops_lb.py` | `OpsLbRuleCreate/Update` | `ops_lb_rule` | 外围/流量 |
| `schemas/ops_turn_latency.py` | `OpsTurnLatency*` | `ops_turn_latency` | 外围/观测 |
| `schemas/pipe_pipeline.py` | `PipeDraftPutRequest`、`PipeValidateRequest`、`PipeDiffRequest`、`PipeMergeParamRequest` | `pipe_pipeline`（profile 行/模板行） | 核心链路一/三 |
| `schemas/sess_record.py` | `SessRecordSave`、`SessRecordUpdate`、`SessMessageIn` 等 | `sess_record`、`sess_message`、`sess_clip` | 外围/会话 |
| `schemas/sess_session.py` | `SessUpdateRequest` | 会话实时更新 | 外围/会话 |
| `schemas/smart_settings.py` | `SmartFetchIn`、`SmartAnalyzeIn` | 智能设置/分析入口 | 外围 |
| `schemas/token.py` | token 请求/响应模型 | 认证 token | 外围/认证 |
| `schemas/tool_definition.py` | `ToolDefinitionParamIn`、`ToolDefinitionCreate/Update`、`ToolDefinitionInvoke` | `tool_definition`、`tool_calendar_event` | 外围/工具 |

> 说明：`pipe_pipeline.py` 等文件中的 DTO 只暴露接口字段；例如 `pipe_pipeline` 表的 `schema_version/base_version/revision/document/patch` 在 DTO 中以 `document`、`baseVersion`、`draftRevision` 等 camelCase 字段出现。

## 3. 全局 ER 总览

图例：

- 实线 `--`：数据库真实外键约束；
- 虚线 `..`：业务软关联（字段值匹配或 JSON 路径引用，无数据库 FK）；
- 基数按“左侧实体 : 右侧实体”阅读；标签写出关联字段。

```mermaid
erDiagram
    bas_cluster ||--o{ bas_machine : "cluster_id -> name (FK RESTRICT)"
    bas_cluster ||--o{ bas_instance : "cluster_id -> name (FK RESTRICT)"
    bas_machine ||--o{ bas_instance : "machine_id -> machine_id (FK SET NULL)"
    bas_machine ||--o{ ops_workload : "machine_id -> machine_id (FK CASCADE)"
    bas_machine ||--o{ mdl_service : "machine_id -> machine_id (FK SET NULL)"
    bas_machine ||--o{ mdl_deployment : "machine_id -> machine_id (FK CASCADE)"
    bas_machine ||--o{ cfg_machine_draft : "machine_id -> machine_id (FK CASCADE)"
    bas_machine ||--o{ cfg_machine_value : "machine_id -> machine_id (FK CASCADE)"
    bas_machine ||--o{ cfg_agent_config_version : "machine_id -> machine_id (FK CASCADE)"
    bas_machine ||--o{ pipe_engine_snapshot : "machine_id -> machine_id (FK CASCADE)"

    mdl_provider ||--o{ mdl_card : "provider_id -> provider_id (FK SET NULL)"
    mdl_backend ||--o{ mdl_card : "backend_name -> backend_name (FK SET NULL)"
    mdl_card ||--o{ mdl_service : "model_id -> model_card_id (FK SET NULL)"
    mdl_card ||--o{ mdl_deployment : "model_id -> model_card_id (FK CASCADE)"
    mdl_service ||--o{ mdl_deployment : "service_id -> service_id (FK CASCADE)"
    mdl_backend ||..o{ meta_catalog_entry : "kind+backend 短名 软关联 stage+backend"
    mdl_card ||--o{ pipe_pipeline_model : "model_id -> model_id (FK SET NULL)"
    mdl_service ||--o{ pipe_pipeline_service : "service_id -> service_id (FK SET NULL)"

    pipe_pipeline ||--o{ pipe_pipeline_model : "id -> pipeline_id (FK CASCADE)"
    pipe_pipeline ||--o{ pipe_pipeline_service : "id -> pipeline_id (FK CASCADE)"
    pipe_pipeline ||..o{ pipe_pipeline : "template_id 软关联 模板行"
    bas_machine }o..|| pipe_pipeline : "profile 软关联 profile 行"
    pipe_pipeline }o..|| cfg_profile_doc : "profile 软关联 profile"
    cfg_profile_doc ||..o{ cfg_machine_draft : "profile -> 机器 profile 软关联"
    cfg_machine_draft }o..|| cfg_agent_config_version : "machine_id + 草稿键 渲染"
    cfg_agent_config_version ||..o{ cfg_machine_value : "machine_id + param_key 漂移比对"

    bas_cluster {
        int id PK
        string name UK "bas_cluster.name 身份键"
        string baseline_profile "profile 回落基线"
    }
    bas_machine {
        int id PK
        string machine_id UK
        string cluster_id FK
        string profile "可空 profile"
    }
    pipe_pipeline {
        int id PK
        string name UK
        string profile UK "非模板行唯一"
        bool is_template
        int template_id "软关联模板行"
        json document
        json patch
        int revision
    }
    pipe_pipeline_model {
        int id PK
        int pipeline_id FK
        string block_id UK
        string model_id "FK -> mdl_card.model_id (SET NULL)"
        json params
        json recommended
    }
    pipe_pipeline_service {
        int id PK
        int pipeline_id FK
        string target UK
        string service_id "FK -> mdl_service.service_id (SET NULL)"
        json params
        json recommended
    }
    cfg_profile_doc {
        string profile PK
        json document
        json env
    }
    cfg_machine_draft {
        int id PK
        string machine_id FK
        string param_key UK
        string value
    }
    cfg_machine_value {
        int id PK
        string machine_id FK
        string param_key UK
        string actual_value
    }
    cfg_agent_config_version {
        string machine_id PK, FK
        int config_version PK
        text yaml_text
        text env_text
    }
    mdl_provider {
        int id PK
        string provider_id UK
        string type
    }
    mdl_backend {
        int id PK
        string backend_name UK
        string kind
        json param_schema
    }
    mdl_card {
        int id PK
        string model_id UK
        string provider_id FK
        string backend_name FK
        json default_load_params
        json kinds
        int metadata_schema_version
        json voice_capabilities
        json emotion_capabilities
        json language_capabilities
        json dialect_capabilities
        json speed_capabilities
    }
    mdl_service {
        int id PK
        string service_id UK
        string machine_id FK
        string kind
        string engine
        string model_card_id FK
    }
    meta_catalog_entry {
        int id PK
        string stage
        string backend
        string name
        string param_type
        string effect
        bool is_deleted
    }
```

## 4. 标识与关联规范

| 标识 | 所属实体 | 语义 | 关联方式 |
|---|---|---|---|
| `bas_cluster.name` | `bas_cluster` | 集群业务身份键 | 被 `bas_machine.cluster_id`、`bas_instance.cluster_id` FK 引用 |
| `bas_machine.machine_id` | `bas_machine` | 机器全局标识 | 被实例、服务、草稿、实际值、下发快照、引擎快照引用 |
| `bas_machine.profile` | `bas_machine` | 机器专用 profile，可空 | 软关联 `pipe_pipeline.profile` / `cfg_profile_doc.profile` |
| `pipe_pipeline.profile` | `pipe_pipeline` | 非模板行的 profile，唯一 | 机器经回落链推导；软关联 `cfg_profile_doc.profile` |
| `pipe_pipeline.id` | `pipe_pipeline` | 管线行主键 | 被 `pipe_pipeline_model.pipeline_id`、`pipe_pipeline_service.pipeline_id` FK 引用 |
| `pipe_pipeline.template_id` | `pipe_pipeline` | 非模板行来源模板 id | 软关联 `pipe_pipeline.id`（当前无 FK） |
| `block_id` | `pipe_pipeline_model` | 指向 `pipe_pipeline.document.blocks.<block_id>` | JSON 路径引用，无 FK |
| `target` | `pipe_pipeline_service` | `@process`、block id 或 node id | JSON 结构引用，无 FK |
| `service_id` | `mdl_service` | 注册服务唯一标识 | 被 `pipe_pipeline_service.service_id`、`mdl_deployment.service_id` 引用 |
| `backend_name` | `mdl_backend` | `kind.name`（如 `llm.chat-completions`） | 被 `mdl_card.backend_name` 引用；目录侧使用短名/别名 |
| `param_key` | `cfg_machine_draft/value` | `<stage>.<name>` | 软关联 `meta_catalog_entry` 的 `stage` + `name` |
| `model_id` | `mdl_card` | 模型卡片标识 | 被 `mdl_service.model_card_id`、`pipe_pipeline_model.model_id` 等引用 |

### 4.1 模型能力元数据扩展（2026-12-17）

`[新增]` 模型卡 `mdl_card` 增加五维能力元数据：`voice_capabilities`（音色）、`emotion_capabilities`（情感控制）、`language_capabilities`（语言）、`dialect_capabilities`（方言）、`speed_capabilities`（语速），以及 `metadata_schema_version`、`capability_source`、`capability_updated_at`。可选规范化关联表 `mdl_card_voice` 保存音色级能力；`meta_catalog_entry` 增加 `capability_key/value_source/depends_on/mutex_group/default_policy/unit/step/ui_group`；`pipe_pipeline_model` 增加 `capability_snapshot/model_metadata_version`。

完整字段定义、取值范围、互斥规则、交互与校验见 [模型元数据维度扩展设计](./model-metadata-extension-design.md)。

## 5. 文档索引

- [集群层级链路：集群 → 机器 → pipeline → 模型/服务 → 参数值](./cluster-pipeline-parameter-chain.md)
- [元数据关系：供应商/后端/模型/服务/全局参数](./metadata-relations.md)
- [模板数据关系：模板 → 全局/模型/服务参数](./template-data-relations.md)
- [引擎实现对照评估：console 数据建模优缺点](./console-engine-modeling-assessment.md)
- [Console 数据模型优化改造方案](./console-optimization-proposals.md)
- [模型元数据维度扩展设计（音色/情感/语言/方言/语速）](./model-metadata-extension-design.md)
