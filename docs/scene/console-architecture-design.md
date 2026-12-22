# Console 模块架构设计文档

> 版本日期：2026-12-17\
> 适用范围：`console/backend`（FastAPI 管理面 + 数据面反代）与 `console/frontend`（Vue 3 SPA）。\
> 事实来源：`console/backend/app`、`console/frontend/src`、`src/speech_to_speech` 及 `docs/scene` 下已有数据关系文档。\
> 关联文档：[数据模型关系总索引](./console-data-model-relations-index.md)、[集群层级链路](./cluster-pipeline-parameter-chain.md)、[元数据关系](./metadata-relations.md)、[模板数据关系](./template-data-relations.md)、[引擎对照评估](./console-engine-modeling-assessment.md)、[优化方案](./console-optimization-proposals.md)。

## 1. 架构定位

Console 是 Speech-to-Speech 引擎的**控制面与运维面**：

- 管理集群、机器、实例、管线/profile、模板、模型/后端/供应商、服务、参数元数据、音色、会话、工具、回调与审计；
- 向部署在各机器上的 agent 提供注册、心跳、配置下发、命令队列、引擎/模型快照上报能力；
- 提供面向浏览器的对话入口，并通过 `/v1/*` 反向代理实时语音、ASR、TTS、声纹、情感等数据面请求；
- 引擎侧 `speech_to_speech` 保持独立运行，console 通过配置文档（PipelineSpec v2）和 agent 协议与其协作。

## 2. 总体架构

```mermaid
flowchart TB
    subgraph FE["console/frontend (Vue 3 + Pinia + Vue Router)"]
        V1["对话面<br/>VoiceView / HistoryView / ToolsView / SettingsView"]
        V2["运维面<br/>Overview / Traffic / Machines / Deploy / Templates / Models / Services / Pipeline / Voices / Audit / Callbacks"]
        ST["stores: auth / pipeline / sessionRecords / ..."]
        API["api/ HTTP client<br/>JWT Bearer + envelope 解包"]
        V1 --> ST
        V2 --> ST
        ST --> API
    end

    subgraph BE["console/backend (FastAPI 单进程)"]
        MW["中间件<br/>RequestId / SecurityHeaders / CORS/SPA"]
        R1["/api/v1/* 管理面<br/>JWT + RBAC 权限码"]
        R2["/api/v1/agent/* agent 面<br/>machine token / 注册码"]
        R3["/api/* demo 匿名面"]
        R4["/v1/* 数据面反代<br/>realtime WS / audio proxy"]
        CORE["core: errors / security / permissions / router_registry / spa"]
        SVC["services: 业务编排 / 配置渲染 / 同步 / 探测 / 审计"]
        REPO["repositories: SQLAlchemy 查询封装"]
        DB[("SQLAlchemy DB<br/>SQLite / PostgreSQL")]
        BG["后台任务<br/>usage sweeper / route log flush / latency indexer / instance monitor"]
        R1 --> SVC
        R2 --> SVC
        R3 --> SVC
        R4 --> SVC
        SVC --> REPO --> DB
        SVC --> BG
        MW --> R1 & R2 & R3 & R4
    end

    subgraph AGENT["机器侧 agent / pipeline"]
        AG["s2s-agent / pipeline 进程"]
        ENG["speech_to_speech 引擎<br/>PipelineSpec v2 / backend_registry / model_registry"]
        AG <--> ENG
    end

    API -->|"HTTPS /api/v1"| MW
    API -->|"WebSocket /v1/realtime"| R4
    AG -->|"register / heartbeat / config pull / report"| R2
    R4 -->|"HTTP / WS 代理"| ENG
    SVC -->|"内部 token /internal/*"| ENG
```

### 2.1 运行形态

- **单进程后端**：console 以单个 uvicorn worker 运行，进程内维护登录限流、配置 TTL 缓存、目录缓存、采集进度、SSE 订阅等；需要跨进程共享的状态落库。
- **配置库**：SQLAlchemy + Alembic 管理；开发/测试常用 SQLite，生产可切 PostgreSQL。启动时 fail-closed：参数目录不可用则拒绝启动。
- **前后端分离构建**：前端构建产物由 `core/spa.py` 挂载为 SPA catch-all；所有 API 路由先于 SPA 注册。
- **agent 与引擎解耦**：console 不直接调用引擎执行业务，配置通过 agent 拉取；仅 pipeline 校验/指标采集等可选路径使用 `S2S_INTERNAL_TOKEN` 调用引擎 `/internal/*`。

### 2.2 后端目录分层

| 目录                                | 职责                                           |
| --------------------------------- | -------------------------------------------- |
| `app/routers/`                    | FastAPI 路由层：参数解析、鉴权依赖、调用 service、返回 envelope |
| `app/schemas/`                    | Pydantic 请求/响应 DTO、字段校验、camelCase 契约         |
| `app/services/`                   | 业务编排：配置渲染、模板绑定、agent 同步、注册表合并、探测、审计、后台任务     |
| `app/repositories/`               | SQLAlchemy 查询封装与持久化细节                        |
| `app/models/`                     | ORM 实体、表关系、索引与约束                             |
| `app/config/`                     | 分层配置（env 默认 + DB 覆盖 + 进程内 TTL 缓存）            |
| `app/core/`                       | 错误模型、安全/JWT、权限码、路由注册、SPA 挂载、日志               |
| `app/middleware/`                 | Request-Id、安全响应头、请求体大小限制                     |
| `app/seed_data/` + `seed_service` | 首次启动种子：模型/后端/服务/模板/草稿/参数目录                   |
| `alembic/`                        | 数据库迁移                                        |

### 2.3 前端目录分层

| 目录                                           | 职责                                                    |
| -------------------------------------------- | ----------------------------------------------------- |
| `src/views/`                                 | 页面级视图（对话、历史、工具、设置、总览、流量、机器、部署、模板、模型、服务、管线、音色、审计、回调）   |
| `src/layouts/ConsoleLayout.vue`              | 统一侧栏 + 顶栏布局，按 `navGroup/navKey/navIcon/navOrder` 生成导航 |
| `src/router/index.ts`                        | 路由表、登录门禁、旧路径重定向                                       |
| `src/stores/`                                | Pinia 状态（auth、pipeline、sessionRecords 等）              |
| `src/api/`                                   | 后端 API 封装与类型                                          |
| `src/features/`、`components/`、`composables/` | 业务组件、通用组件与组合式逻辑                                       |
| `src/i18n/`、`styles/`、`types/`、`utils/`      | 国际化、主题样式、TS 类型、权限工具（与后端 `core/permissions.py` 镜像）     |

## 3. 数据模型设计

数据模型按四个领域划分；完整字段、外键、约束与 Mermaid 关系图见 [数据模型关系总索引](./console-data-model-relations-index.md) 及三份链路文档。

### 3.1 领域划分

| 领域     | 核心表                                                                                                                                                                                                                                   | 说明                                            |
| ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------- |
| 集群与实例  | `bas_cluster`、`bas_machine`、`bas_instance`、`ops_workload`、`ops_lb_rule`                                                                                                                                                               | 集群身份、机器注册与心跳、实例调度、负载与 LB 规则                   |
| 管线与配置  | `pipe_pipeline`、`pipe_pipeline_model`、`pipe_pipeline_service`、`cfg_profile_doc`、`cfg_machine_draft`、`cfg_machine_value`、`cfg_agent_config_version`、`cfg_config`、`cfg_front_setting`                                                   | PipelineSpec v2 文档、模板绑定、运行时基底/草稿/快照/实际值、控制台配置 |
| 模型与元数据 | `mdl_provider`、`mdl_backend`、`mdl_card`、`mdl_service`、`mdl_deployment`、`meta_catalog_entry`、`meta_catalog_console_entry`、`pipe_engine_snapshot`                                                                                       | 供应商/后端/模型卡/服务注册、参数目录、机器端引擎快照                  |
| 模板与参数  | `cfg_template`、`cfg_template` 字段 JSON、`meta_catalog_*`                                                                                                                                                                                | 参数片段模板与管线模板（`pipe_pipeline.is_template=true`） |
| 会话与运营  | `sess_record`、`sess_message`、`sess_clip`、`tool_definition`、`tool_calendar_event`、`bas_voice`、`cb_target`、`cb_delivery_log`、`ops_audit`、`ops_turn_latency`、`ops_token_*`、`ops_route_log`、`deploy_agent_sync_run`、`ops_machine_command` | 对话记录、工具、音色、回调、审计与观测、同步/命令记录                   |
| 认证     | `bas_user`                                                                                                                                                                                                                            | 用户、密码哈希、角色（admin/operator）                    |

### 3.2 核心 ER 关系

```mermaid
erDiagram
    bas_cluster ||--o{ bas_machine : "cluster_id -> name (FK)"
    bas_cluster ||--o{ bas_instance : "cluster_id -> name (FK)"
    bas_machine ||--o{ bas_instance : "machine_id (FK)"
    bas_machine ||--o{ mdl_service : "machine_id (FK)"
    bas_machine ||--o{ cfg_machine_draft : "machine_id (FK)"
    bas_machine ||--o{ cfg_machine_value : "machine_id (FK)"
    bas_machine ||--o{ cfg_agent_config_version : "machine_id (FK)"
    bas_machine }o..|| pipe_pipeline : "profile 软关联 非模板行"
    bas_machine }o..|| cfg_profile_doc : "profile 解析软关联"

    pipe_pipeline ||--o{ pipe_pipeline_model : "pipeline_id (FK)"
    pipe_pipeline ||--o{ pipe_pipeline_service : "pipeline_id (FK)"
    pipe_pipeline ||..o{ pipe_pipeline : "template_id 软关联模板行"
    pipe_pipeline_model }o--|| mdl_card : "model_id (FK)"
    pipe_pipeline_service }o--|| mdl_service : "service_id (FK)"

    mdl_provider ||--o{ mdl_card : "provider_id (FK)"
    mdl_backend ||--o{ mdl_card : "backend_name (FK)"
    mdl_card ||--o{ mdl_service : "model_card_id (FK)"
    mdl_card ||--o{ mdl_deployment : "model_card_id (FK)"
    mdl_service ||--o{ mdl_deployment : "service_id (FK)"
    mdl_backend ||..o{ meta_catalog_entry : "stage+backend 软关联"

    pipe_pipeline }o..|| cfg_profile_doc : "profile 软关联"
    cfg_profile_doc ||..o{ cfg_machine_draft : "profile 基底 + 机器草稿"
    cfg_machine_draft }o..|| cfg_agent_config_version : "渲染快照"
    cfg_agent_config_version ||..o{ cfg_machine_value : "期望/实际漂移"
```

### 3.3 关键实体与约束摘要

| 实体                         | 主键/业务键                                              | 关键关联                               | 关键约束                                           |
| -------------------------- | --------------------------------------------------- | ---------------------------------- | ---------------------------------------------- |
| `bas_cluster`              | `id` / `name` 唯一                                    | 被机器、实例 `cluster_id` FK 引用          | 删除受 `RESTRICT` 保护                              |
| `bas_machine`              | `id` / `machine_id` 唯一                              | `cluster_id` FK；`profile` 软关联      | token/register\_code 哈希唯一可空                    |
| `bas_instance`             | `id` / `instance_id` 唯一                             | `cluster_id`、`machine_id` FK       | 机器删除 `SET NULL`                                |
| `pipe_pipeline`            | `id` / `name` 唯一                                    | `profile` 非模板行唯一；`template_id` 软关联 | `revision` 乐观锁；模板行 `profile=NULL`              |
| `pipe_pipeline_model`      | `id` / `(pipeline_id, block_id)` 唯一                 | `pipeline_id` FK；`model_id` FK     | `params` 为文档镜像，`recommended` 快照                |
| `pipe_pipeline_service`    | `id` / `(pipeline_id, target)` 唯一                   | `pipeline_id`、`service_id` FK      | `params` 独立存储，无 revision                       |
| `cfg_profile_doc`          | `profile` PK                                        | 被渲染逻辑按 profile 读取                  | 保存 YAML 基底与 env                                |
| `cfg_machine_draft`        | `(machine_id, param_key)` 唯一                        | `machine_id` FK                    | 机器级覆盖，字符串存储                                    |
| `cfg_machine_value`        | `(machine_id, param_key)` 唯一                        | `machine_id` FK                    | agent 上报实际值，密钥过滤                               |
| `cfg_agent_config_version` | `(machine_id, config_version)` PK                   | `machine_id` FK                    | 每机保留最近 5 版；etag 覆盖 yaml+env                    |
| `mdl_provider`             | `id` / `provider_id` 唯一                             | 被 `mdl_card.provider_id` 引用        | API key 加密存储                                   |
| `mdl_backend`              | `id` / `backend_name` 唯一                            | 被 `mdl_card.backend_name` 引用       | `backend_name = kind.name`；`param_schema` JSON |
| `mdl_card`                 | `id` / `model_id` 唯一                                | `provider_id`、`backend_name` FK；`mdl_card_voice` 可选关联 | `kinds` 支持多阶段；`default_load_params` JSON；五维能力元数据（音色/情感/语言/方言/语速）`[新增]` |
| `mdl_service`              | `id` / `service_id` 唯一                              | `machine_id`、`model_card_id` FK    | `kind/engine` 决定服务类型与匹配规则                      |
| `mdl_deployment`           | `id` / `(machine_id, model_card_id, service_id)` 唯一 | 三个 FK 均级联                          | 记录 `startup_params` 与 `agent_state`            |
| `meta_catalog_entry`       | `id` / `(stage, backend, name)` 部分唯一                | `backend` 软关联 backend              | 软删 `is_deleted`；effect/exposure/scope/risk     |
| `cfg_template`             | `id` / `name` 唯一                                    | `fields_json.key` 软关联目录            | effect=runtime/restart；status 状态机              |

### 3.4 数据所有权与一致性规则

- **编辑态**：`pipe_pipeline(is_template=false, profile)` 的 `document` 是 profile 配置编辑事实源；`pipe_pipeline(is_template=true)` 是模板事实源。
- **运行态**：`cfg_profile_doc` 是当前渲染基底，`cfg_machine_draft` 是机器级覆盖，`cfg_agent_config_version` 是下发快照，`cfg_machine_value` 是机器实际值。
- **模板绑定**：`pipe_pipeline_model.params` 是文档 block settings 的镜像；`pipe_pipeline_service.params` 独立于文档；服务参数当前不参与 revision。
- **模型/服务注册**：`mdl_*` 为 console 快照，agent 上报通过保守合并写入，不反向修改引擎全局注册表；`managed_*` 管理字段不被同步覆盖。
- **参数元数据**：`mdl_backend.param_schema` 来自引擎反射；`meta_catalog_entry` 承载运维元数据；两者当前存在双源与优先级差异（见第 8 节）。

### 3.5 模型能力元数据扩展 `[新增-2026-12-17]`

`mdl_card` 增加 `metadata_schema_version`、`voice_capabilities`、`emotion_capabilities`、`language_capabilities`、`dialect_capabilities`、`speed_capabilities`、`capability_source`、`capability_updated_at`；`meta_catalog_entry` 增加 `capability_key/value_source/depends_on/mutex_group/default_policy/unit/step/ui_group/capability_order`；`pipe_pipeline_model` 增加 `capability_snapshot/model_metadata_version`。模型选择、参数面板、预览、模板绑定与能力说明共用同一份能力元数据和 `capability_validator` 校验，互斥组合在保存/预览/渲染前拦截。完整字段定义、取值范围、交互与校验见 [model-metadata-extension-design.md](./model-metadata-extension-design.md)。

## 4. 接口设计

### 4.1 通用约定

| 约定          | 规则                                                                             |
| ----------- | ------------------------------------------------------------------------------ |
| 管理面前缀       | `/api/v1/*`，需 `Authorization: Bearer <JWT>`，按 `console:<资源>:<动作>` 权限码鉴权        |
| agent 面前缀   | `/api/v1/agent/*`，注册用一次性注册码，其余用 machine token（与用户 JWT 分离）                      |
| demo 匿名面    | `/api/*`，匿名、无 envelope，位于 API 组末尾、SPA 之前                                       |
| 数据面反代       | `/v1/realtime`（WebSocket）、`/v1/audio/*`（ASR/TTS/声纹/情感）                         |
| 成功 envelope | `{"code": 200, "message": "success", "data": ...}`（`/health`、`/api/config` 例外） |
| 失败 envelope | `{"code": "<机器码>", "message": "<人读说明>", "detail": [], "requestId": "..."}`     |
| 时间格式        | UTC ISO 8601，`Z` 后缀（`iso_utc`）                                                 |
| 分页          | `PageData { list, total, page, pageSize }`                                     |
| 乐观锁         | `pipe_pipeline.revision`、`cfg` baseVersion、模板更新 `revision`；冲突返回 409            |
| 错误处理        | 业务抛 `ApiError(code, message, status, detail)`，统一 handler 输出；禁止回显输入值            |
| 请求追踪        | `RequestIdMiddleware` 写入 `request.state.request_id` 并回显错误体                     |
| 响应头安全       | `SecurityHeadersMiddleware` 默认 CSP `self`，上传路径放宽并限制大小                          |

### 4.2 认证与权限

- 登录：`POST /api/v1/auth/login` → access/refresh token；`POST /api/v1/auth/refresh`；`GET /api/v1/auth/me`。
- 密码使用 bcrypt；登录失败按 IP 限流（进程内窗口）。
- 角色：`admin`、`operator`；权限码映射集中在 `app/core/permissions.py`，前端 `utils/permissions.ts` 镜像。
- 权限码命名：`console:<domain>:<action>`，例如 `console:machine:query`、`console:pipeline-template:write`、`console:model:write`、`console:catalog:query`。

### 4.3 管理面接口分组

| 路由模块                            | 前缀                                                            | 关键接口                                                                                                                                                                                                                                                                                                          | 权限/说明                                                                             |                                       |                              |          |             |            |
| ------------------------------- | ------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- | :------------------------------------ | :--------------------------- | :------- | :---------- | :--------- |
| `auth`                          | `/api/v1/auth`                                                | `POST /login`、`POST /refresh`、`GET /me`                                                                                                                                                                                                                                                                       | 登录/刷新匿名，其余需登录                                                                     |                                       |                              |          |             |            |
| `catalog`                       | `/api/v1`                                                     | `GET /catalog`                                                                                                                                                                                                                                                                                                | 参数目录查询                                                                            |                                       |                              |          |             |            |
| `meta_catalog`                  | `/api/v1/meta-catalog`                                        | `GET/POST /entries`、`GET/PUT/DELETE /entries/{id}`、`POST /entries/{id}/restore`、`GET /export`                                                                                                                                                                                                                 | query=admin/operator；write=admin                                                  |                                       |                              |          |             |            |
| `cfg_config`                    | `/api/v1`                                                     | `GET/PUT /config`、`GET /config/schema`                                                                                                                                                                                                                                                                        | 控制台配置（库优先、env 兜底）                                                                 |                                       |                              |          |             |            |
| `cfg_templates`                 | `/api/v1/templates`                                           | `GET/POST ""`、`GET/PUT/DELETE /{id}`                                                                                                                                                                                                                                                                          | 参数模板 CRUD                                                                         |                                       |                              |          |             |            |
| `pipe_templates`                | `/api/v1/pipeline/templates`                                  | `GET/POST ""`、`POST /validate`、`GET/PUT/DELETE /{id}`、`POST /{id}/apply-draft`、`GET /{id}/bindings`、`PUT /{id}/bindings/models/{block_id}`、`PUT /{id}/bindings/services/{target}`、`POST /{id}/bindings/apply-recommended`                                                                                     | 管线模板与绑定工作台；`query`/`write`                                                        |                                       |                              |          |             |            |
| `pipe_pipeline`                 | `/api/v1/pipeline`                                            | `GET/PUT /{profile}/draft`、`POST /{profile}/draft/discard`、`POST /{profile}/validate`、`POST /{profile}/diff`、`POST /{profile}/upgrade/preview`、`GET /{profile}/graph`、`GET /pipelines`、`GET /pipelines/{id}`、`POST /pipelines/{id}/save-as-template`、`GET /events`、`GET /graph`、`POST /draft/merge-param`     | 管线编辑器与事件/图查询；写/发布管理员                                                              |                                       |                              |          |             |            |
| `bas_clusters`                  | `/api/v1`                                                     | `GET/POST /clusters`、`GET/PUT/DELETE /clusters/{name}`、`POST /clusters/{name}/switch`                                                                                                                                                                                                                         | 集群管理；switch 审计留痕                                                                  |                                       |                              |          |             |            |
| `bas_machines`                  | `/api/v1/machines`                                            | `GET/POST ""`、`GET/PUT/DELETE /{machine_id}`、`GET/PUT /{machine_id}/workloads`、`GET /{machine_id}/config`、`GET /{machine_id}/drift`、`GET/PUT/DELETE /{machine_id}/draft`、`POST /{machine_id}/deploy`、`POST/GET /{machine_id}/commands`、`POST /{machine_id}/agent-sync`、\`GET /{machine\_id}/agent-sync/latest | progress`、`POST /register-test`、`POST /{machine\_id}/test`、`POST /auto-register\` | 机器管理、配置下发、命令、同步；operate=admin         |                              |          |             |            |
| `bas_instances`                 | `/api/v1`                                                     | `GET/POST /instances`、`GET/DELETE /instances/{id}`、`PUT /instances/{id}/machine`、\`POST /instances/{id}/drain                                                                                                                                                                                                 | undrain                                                                           | probe`、`GET /instances/{id}/metrics\` | 实例调度与健康；hangup 路由按开关注册       |          |             |            |
| `mdl_models`                    | `/api/v1`                                                     | `GET /models`（支持 `kind/language/dialect/emotion/voice_mode/supports_speed` 过滤）、`GET /models/backends/{backend_name}`、`GET /models/{model_id}/config-params`（返回 `capabilities` 与参数能力元数据）、`POST/PUT /models`、`POST /models/sync`、`POST /models/{model_id}/preview` `[新增]` | 模型卡查询/写/同步、能力元数据与效果预览；保存/绑定/预览均走 `capability_validator`                                            |                                       |                              |          |             |            |
| `mdl_backends`                  | `/api/v1`                                                     | `GET/POST /backends`、`GET/PUT/DELETE /backends/{backend_name}`                                                                                                                                                                                                                                                | 后端注册；query/write                                                                  |                                       |                              |          |             |            |
| `mdl_providers`                 | `/api/v1`                                                     | `GET/POST /providers`、`GET/PUT/DELETE /providers/{provider_id}`                                                                                                                                                                                                                                               | 供应商注册；API key 掩码返回                                                                |                                       |                              |          |             |            |
| `mdl_services`                  | `/api/v1`                                                     | `GET /services/deployments`、`GET/POST /services`、`GET/PUT/DELETE /services/{service_id}`                                                                                                                                                                                                                      | 服务注册与部署查询；query/write                                                             |                                       |                              |          |             |            |
| `cfg_profiles`                  | `/api/v1`                                                     | `GET/POST/DELETE /profiles/{profile}/draft`、`GET /profiles/{profile}/audit`                                                                                                                                                                                                                                   | profile 草稿与审计                                                                     |                                       |                              |          |             |            |
| `bas_voices`                    | `/api/v1`                                                     | `GET/POST /voices`、`GET/PATCH/DELETE /voices/{id}`、\`GET /voices/{id}/audio                                                                                                                                                                                                                                   | preview`、`POST /voices/{id}/duplicate                                             | bind                                  | retry`、`GET /voices/backends | models\` | 音色管理与试听/预计算 |            |
| `sess_records`                  | `/api/v1/session-records`                                     | `GET/POST ""`、`GET/PATCH/DELETE /{id}`、`POST /batch-delete`、消息与片段子资源                                                                                                                                                                                                                                          | 会话记录、消息、音频片段                                                                      |                                       |                              |          |             |            |
| `tool_definitions`              | `/api/v1/tools`                                               | `GET/POST ""`、`GET/PUT/DELETE /{id}`、\`POST /{id}/copy                                                                                                                                                                                                                                                        | invoke`、`PUT /{id}/enabled\`                                                      | 会话工具管理                                |                              |          |             |            |
| `cb_callbacks`                  | `/api/v1/callbacks`                                           | `GET/POST /targets`、`GET/PUT/DELETE /targets/{id}`、`POST /targets/{id}/test`、`GET /logs`                                                                                                                                                                                                                      | 回调目标与投递日志                                                                         |                                       |                              |          |             |            |
| `live_transcripts`              | `/api/v1/live-transcripts`                                    | `GET /stream`（SSE）                                                                                                                                                                                                                                                                                            | 实时转写流，复用 `console:callback:query`                                                 |                                       |                              |          |             |            |
| `ops_lb`                        | `/api/v1/lb`                                                  | `GET /policy`、`GET/POST /rules`、`PUT/DELETE /rules/{id}`、`GET /route-stats`                                                                                                                                                                                                                                   | LB 策略/规则；规则写 admin                                                                |                                       |                              |          |             |            |
| `ops_tokens`                    | `/api/v1/tokens`                                              | \`GET /summary                                                                                                                                                                                                                                                                                                | trend                                                                             | distribution                          | egress                       | policy   | backends\`  | Token 观测只读 |
| `ops_turn_latency`              | `/api/v1`                                                     | `GET /turn-latency`                                                                                                                                                                                                                                                                                           | 轮次延迟查询                                                                            |                                       |                              |          |             |            |
| `ops_traffic`                   | `/api/v1`                                                     | `GET /traffic/latency-stats`、`GET /traffic/settings`                                                                                                                                                                                                                                                          | 只读流量快照                                                                            |                                       |                              |          |             |            |
| `ops_audit`                     | `/api/v1/audit`                                               | `GET ""`、`GET /export`                                                                                                                                                                                                                                                                                        | 审计查询/CSV 导出（export admin）                                                         |                                       |                              |          |             |            |
| `logs`                          | `/api/v1`                                                     | `GET /logs`、`POST /logs/analyze`                                                                                                                                                                                                                                                                              | 日志读取/分析                                                                           |                                       |                              |          |             |            |
| `smart_settings`                | `/api/v1/smart-settings`                                      | `POST /fetch`、`POST /analyze`                                                                                                                                                                                                                                                                                 | 智能设置；analyze 独立权限码                                                                |                                       |                              |          |             |            |
| `cfg_front_settings`            | `/api/v1/settings`                                            | `GET/PUT /front`、`POST /front/reset`                                                                                                                                                                                                                                                                          | 前台字段目录与账号级设置                                                                      |                                       |                              |          |             |            |
| `sessions`                      | `/api/v1`                                                     | `POST /sessions/update`                                                                                                                                                                                                                                                                                       | 会话热更                                                                              |                                       |                              |          |             |            |
| `runtime` / `status` / `health` | `/api/v1`、`/health`                                           | 运行态/状态/健康检查                                                                                                                                                                                                                                                                                                   | 健康检查不走 envelope                                                                   |                                       |                              |          |             |            |
| `realtime`                      | `/api/v1/realtime/ticket`、`/v1/realtime`、`/v1/realtime/calls` | 实时会话票据、WebSocket 反代、WebRTC calls                                                                                                                                                                                                                                                                              | 数据面代理；WS 由 LB 选台                                                                  |                                       |                              |          |             |            |
| `audio_proxy`                   | `/v1/audio/*`                                                 | `/transcriptions`、`/speech`、`/embeddings`、`/emotion` 及 capability/health                                                                                                                                                                                                                                      | 数据面反向代理，独立错误体                                                                     |                                       |                              |          |             |            |

### 4.4 agent 面接口

| 接口                                                | 认证            | 作用                                           |
| ------------------------------------------------- | ------------- | -------------------------------------------- |
| `POST /api/v1/agent/register`                     | 一次性注册码（请求体）   | 注册机器并换取 machine token；码用过即焚                  |
| `POST /api/v1/agent/heartbeat`                    | machine token | 心跳、负载清单、资源摘要、token 增量合并上报                    |
| `GET /api/v1/agent/config`                        | machine token | 拉取渲染后的 YAML/env 与版本；`If-None-Match` 命中返回 304 |
| `POST /api/v1/agent/config/report`                | machine token | 上报实际生效配置，计算 `drift_count`                    |
| `POST /api/v1/agent/config/ack`                   | machine token | 确认落地结果；`ok=false` 不留下发快照                     |
| `POST /api/v1/agent/pipeline/report`              | machine token | 上报引擎快照（catalog/graph/engine\_info）           |
| `POST /api/v1/agent/model-cards`                  | machine token | 上报模型卡/后端快照，触发保守合并                            |
| `POST /api/v1/agent/model-deployments`            | machine token | 上报服务/部署快照与校验结果                               |
| `GET /api/v1/agent/commands`                      | machine token | 拉取命令（领取即置 `dispatched`）                      |
| `POST /api/v1/agent/commands/{command_id}/report` | machine token | 回报命令执行结果                                     |
| `POST /api/v1/agent/instances/drain`、`/probe`     | machine token | 实例排空/探测结果                                    |
| `POST /api/v1/agent/logs`、`/turn-latency`         | machine token | 日志与轮次延迟上报                                    |

### 4.5 关键接口契约示例

#### 登录

```http
POST /api/v1/auth/login
Content-Type: application/json

{"username": "admin", "password": "******"}
```

```json
{
  "code": 200,
  "message": "success",
  "data": {
    "access_token": "<jwt>",
    "refresh_token": "<jwt>",
    "token_type": "bearer",
    "user": {"username": "admin", "role": "admin"}
  }
}
```

#### 读取/保存管线草稿

```http
GET /api/v1/pipeline/prod/draft
Authorization: Bearer <jwt>
```

```json
{
  "code": 200,
  "message": "success",
  "data": {
    "document": {"schema_version": 2, "models": {}, "blocks": {}, "nodes": {}, "runtime": {}, "pipelines": {}},
    "baseVersion": 3,
    "draftRevision": 7,
    "schemaVersion": 2,
    "fromDraft": true,
    "pipelineId": 12,
    "templateId": null,
    "isTemplate": false
  }
}
```

保存：`PUT /api/v1/pipeline/prod/draft`，请求体包含 `document`、`baseVersion`、`draftRevision`；`baseVersion` 不匹配返回 409 `base_version_conflict`，`draftRevision` 冲突返回 409 `draft_revision_conflict`。

#### 模板绑定与推荐参数

```http
GET /api/v1/pipeline/templates/5/bindings
Authorization: Bearer <jwt>
```

返回 `globals[]`、`models[]`、`services[]` 及各自的 `current/recommended/off` 和候选列表；一键应用：

```http
POST /api/v1/pipeline/templates/5/bindings/apply-recommended
{"ctx": "global:*", "revision": 7}
```

`ctx` 支持 `global:*`、`model:<block_id>`、`model:*`、`service:<target>`、`service:*`；模型/全局回写 document 并递增 revision，服务参数仅更新绑定表。

#### 模型可配置参数

```http
GET /api/v1/models/<model_id>/config-params
Authorization: Bearer <jwt>
```

返回该模型按 `kinds` 与 `backend_name` 合并后的参数定义与默认值，供部署/参数设置弹窗自动填充 `api_key`、`base_url`、`model_name`、`backend` 等公共参数。

#### agent 拉取配置

```http
GET /api/v1/agent/config
Authorization: Bearer <machine-token>
If-None-Match: W/"cfg-abc123"
```

- 内容变化：返回 envelope，`data` 含 `config_version`、`yaml_text`、`env_text`、`etag`；
- 未变化：HTTP 304，响应头带当前 `ETag`；
- 配置内容不变时版本号不递增，etag 对 YAML + env 联合寻址。

### 4.6 权限码速查

| 权限码                                                            | admin | operator      | 用途                                  |
| -------------------------------------------------------------- | ----- | ------------- | ----------------------------------- |
| `console:cluster:query/switch`                                 | ✓     | ✓             | 集群查询与视图切换审计                         |
| `console:cluster:create/update/delete`                         | ✓     | -             | 集群写操作                               |
| `console:machine:query`                                        | ✓     | ✓             | 机器/配置/命令查询                          |
| `console:machine:create/update/delete/operate`                 | ✓     | -             | 机器建档、部署、命令下发、测试、agent-sync          |
| `console:token:query`、`console:lb:query`、`console:audit:query` | ✓     | ✓             | 观测查询                                |
| `console:lb:rule:write`、`console:audit:export`                 | ✓     | -             | LB 规则写、审计导出                         |
| `console:callback:query` / `console:callback:manage`           | ✓ / ✓ | ✓ / -         | 回调查询 / 管理                           |
| `console:template:*`                                           | ✓     | query         | 参数模板                                |
| `console:pipeline-template:query/write`                        | ✓     | query / -     | 管线模板与绑定                             |
| `console:smart:analyze`                                        | ✓     | ✓             | 智能分析                                |
| `console:session:query/write`                                  | ✓     | ✓             | 会话记录                                |
| `console:tool:query/create/update/delete`                      | ✓     | ✓             | 会话工具（全局作用域/内置删除由 service 再校验 admin） |
| `console:settings:query/write`                                 | ✓     | ✓             | 前台设置                                |
| `console:model:query/write/sync`                               | ✓     | query / - / - | 模型/后端/供应商                           |
| `console:service:query/write`                                  | ✓     | query / -     | 服务注册                                |
| `console:catalog:query/write`                                  | ✓     | query / -     | 参数元数据                               |

## 5. 核心逻辑流程

### 5.1 启动与初始化（Lifespan）

```mermaid
flowchart TD
    A["启动 FastAPI lifespan"] --> B["加载参数目录 catalog_service.load()<br/>加载配置登记表 _schema.items()"]
    B --> C{"目录可用?"}
    C -- 否 --> X["抛出 RuntimeError 拒绝启动"]
    C -- 是 --> D["config_store.seed_missing<br/>首次启动播种配置默认值"]
    D --> E["bootstrap_service.ensure_default_admin"]
    E --> F["bas_instance_seed.apply_seed"]
    F --> G["seed_service.apply_seeds<br/>模型/后端/模板/服务/草稿/管线模板"]
    G --> H["sync_model_cards_from_seed"]
    H --> I["pipe_model_status_service.refresh_all<br/>vad/stt/llm/tts 连通性"]
    I --> J["启动后台任务<br/>usage sweeper / latency indexer / route log flush / instance monitor"]
    J --> K["按需启动 LB 首轮 probe"]
```

### 5.2 认证与鉴权

```mermaid
flowchart LR
    A["前端 LoginView"] --> B["POST /api/v1/auth/login"]
    B --> C["auth_service 校验 bcrypt + 登录限流"]
    C --> D["签发 JWT access/refresh"]
    D --> E["Pinia auth store 持久化 token"]
    E --> F["api client 自动附加 Bearer"]
    F --> G["require_user 解析 CurrentUser"]
    G --> H["require_permission(code)<br/>查 PERMISSION_ROLES"]
    H --> I{"角色允许?"}
    I -- 否 --> J["403 forbidden"]
    I -- 是 --> K["进入路由 handler"]
```

### 5.3 参数目录与元数据

```mermaid
flowchart LR
    A["引擎 backend_registry / arguments dataclass"] --> B["param_schema_for 反射"]
    B --> C["mdl_backend.param_schema"]
    D["meta_catalog_entry<br/>DB 参数目录"] --> E["catalog_service.load<br/>TTL 缓存"]
    C --> F["mdl_model_config_service<br/>/models/{id}/config-params"]
    E --> F
    F --> G["按 kinds/backend 合并参数<br/>补默认值 api_key/base_url/model_name/backend"]
    H["meta_catalog CRUD"] --> I["_schema.invalidate / catalog_service.invalidate"]
    I --> E
```

- 参数目录是启动前置条件；`meta_catalog` CRUD 后立即失效本进程缓存，无需重启。
- 参数元数据同时服务参数管理页、模板字段校验、部署参数设置弹窗。

### 5.4 管线草稿、校验与模板

```mermaid
flowchart TD
    A["打开管线编辑器"] --> B["GET /pipeline/{profile}/draft"]
    B --> C["pipe_document_service.read_or_init"]
    C --> D["返回 document / baseVersion / draftRevision"]
    D --> E["编辑 document"]
    E --> F["PUT /pipeline/{profile}/draft"]
    F --> G{"baseVersion 与 live 一致?"}
    G -- 否 --> X["409 base_version_conflict"]
    G -- 是 --> H{"draftRevision CAS 成功?"}
    H -- 否 --> Y["409 draft_revision_conflict"]
    H -- 是 --> I["写入 pipe_pipeline.document<br/>revision += 1 + 审计"]
    I --> J["POST /pipeline/{profile}/validate"]
    J --> K{"校验层级选择<br/>engine > runtime > structural"}
    K --> L["renderer.dump_yaml + pipe_validate_service.validate"]
    L --> M["返回 ok/engine_version/supported_schema/diagnostics/mode"]
    N["模板 apply-draft"] --> O["复制 document 到 profile 行<br/>回填 template_id，revision += 1"]
    O --> P["注意：当前不复制模型/服务绑定"]
```

### 5.5 机器接入、配置下发与漂移

```mermaid
sequenceDiagram
    participant U as 用户/Console
    participant C as console backend
    participant A as 机器 agent
    participant P as speech_to_speech 引擎
    U->>C: POST /machines/auto-register 或 register-test
    C-->>U: 生成一次性注册码 / 待接入机器
    A->>C: POST /api/v1/agent/register (注册码)
    C-->>A: machine token
    loop 周期
        A->>C: POST /api/v1/agent/heartbeat (负载/资源/token)
        C-->>A: ok
    end
    U->>C: PUT /machines/{id}/draft 或 POST /machines/{id}/deploy
    C->>C: resolve_machine_profile(machine.profile -> cluster.baseline_profile -> prod)
    C->>C: render_target: cfg_profile_doc + cfg_machine_draft -> cfg_agent_config_version
    A->>C: GET /api/v1/agent/config (If-None-Match)
    alt 内容变化
        C-->>A: 200 + yaml_text/env_text + etag
        A->>P: 落地配置并重启/重载
        A->>C: POST /api/v1/agent/config/ack (ok)
        C->>C: yaml_hash 标记 ack:，保留可回滚快照
    else 未变化
        C-->>A: 304 + 当前 ETag
    end
    A->>C: POST /api/v1/agent/config/report (实际值)
    C->>C: 过滤密钥键 + 比对期望值 -> drift_count + cfg_machine_value
```

### 5.6 Agent 同步与模型/服务注册表合并

```mermaid
flowchart LR
    U["用户点击 Deploy/机器页同步"] --> S["POST /machines/{id}/agent-sync"]
    S --> Q["deploy_agent_sync_service.run_agent_sync<br/>发命令/等待 agent 回执/落 deploy_agent_sync_run"]
    Q --> R["agent 上报 pipeline/model-cards/model-deployments"]
    R --> P1["pipe_agent_sync_service<br/>更新 pipe_engine_snapshot"]
    R --> P2["mdl_registry_sync_service<br/>保守合并 mdl_backend/mdl_card/mdl_service/mdl_deployment"]
    P2 --> M{"多机版本冲突?"}
    M -- 是 --> D["记录 drift，不挑选赢家"]
    M -- 否 --> W["写快照 + 诊断 ok/partial/failed"]
    W --> O["前端展示同步回执与未登记项诊断"]
```

### 5.7 数据面：LB 选台与实时/音频反代

```mermaid
flowchart TD
    A["浏览器/客户端"] --> B["POST /api/v1/realtime/ticket<br/>JWT 鉴权 + 会话票据"]
    B --> C["LB 选台策略<br/>least / rr / lat + 规则匹配"]
    C --> D["WebSocket /v1/realtime 反代"]
    D --> E["目标 pipeline 实例"]
    F["POST /v1/audio/transcriptions|speech|embeddings|emotion"] --> G["audio_proxy 反代"]
    G --> E
    H["ops_instance_monitor<br/>健康探测/能力探测/容量"] --> C
    I["ops_route_log_writer<br/>5s 批量落库"] --> J["ops_route_log / route-stats"]
```

- `realtime` 负责票据与 WebSocket 反代；`audio_proxy` 负责 ASR/TTS/声纹/情感 HTTP 反代。
- 反代路径的错误体保持 pipeline 风格，不套 console envelope；`SecurityHeadersMiddleware` 对这些路径豁免请求体大小拦截。
- LB 策略、规则、实例健康状态在 `ops_lb_rule`、`bas_instance` 与后台探测任务之间联动。

### 5.8 模型能力元数据与校验流程 `[新增-2026-12-17]`

```mermaid
flowchart LR
    A["mdl_card 五维能力<br/>voice/emotion/language/dialect/speed"] --> C["capability_validator"]
    B["meta_catalog_entry<br/>capability_key/depends_on/mutex_group"] --> C
    D["bas_voice / mdl_card_voice"] --> C
    E["模型选择/参数面板/模板绑定/预览参数"] --> C
    C --> F{"范围/依赖/互斥/音色可用性"}
    F -- 通过 --> G["保存绑定 / 生成预览 / 渲染下发"]
    F -- 失败 --> H["400 + 字段级错误码与修复建议"]
    G --> I["pipe_pipeline_model.capability_snapshot<br/>+ model_metadata_version"]
```

- 模型选择器按能力过滤并展示徽标；参数面板按 `ui_group/capability_key` 动态分组，默认值优先级为 用户值 > 模型能力默认 > 目录默认 > backend schema 默认。
- 模型切换时保留兼容值，不兼容值重置并提示；模板绑定保存能力快照，模型元数据变化后标记 `stale`，不自动覆盖用户参数。
- 效果预览通过 `POST /models/{model_id}/preview` 先校验能力再合成，预览不写入管线配置。

### 5.9 可观测与后台任务

| 后台任务                                    | 周期/触发             | 作用                           |
| --------------------------------------- | ----------------- | ---------------------------- |
| `usage_sweeper`                         | 定时 sleep          | 回收静默计量会话（demo limiter 开启时）   |
| `_route_log_flush_loop`                 | 每 5s              | 批量落库路由记账                     |
| `ops_turn_latency_indexer`              | 常驻                | 读取 pipeline 日志索引轮次延迟         |
| `ops_instance_monitor`                  | 常驻（allocator 开启时） | 实例健康/容量/能力探测                 |
| `pipe_model_status_service.refresh_all` | 启动时               | vad/stt/llm/tts 连通性检测落库      |
| `deploy_agent_sync_service` 进度          | 进程内               | agent-sync 阶段/百分比/已采条目，重启后清空 |

## 6. 前端架构

### 6.1 路由与页面映射

```mermaid
flowchart LR
    L["/console/login<br/>LoginView"] --> A["ConsoleLayout"]
    A --> F1["/ 对话 VoiceView<br/>/history HistoryView<br/>/tools ToolsView<br/>/settings SettingsView"]
    A --> O1["/console/overview OverviewView<br/>/console/traffic TrafficView"]
    A --> O2["/console/machines InstancesView<br/>/console/deploy DeployView<br/>/console/templates TemplatesView<br/>/console/models ModelsView<br/>/console/services ServicesView"]
    A --> O3["/console/pipeline PipelineView（隐藏）<br/>/console/deploy/profile → deploy 重定向"]
    A --> O4["/console/voices VoicesView<br/>/console/audit AuditView<br/>/console/callbacks CallbacksView"]
```

- 路由守卫：`requiresAuth` 页面未登录跳转 `/console/login?next=...`；已登录访问登录页跳 `/console`。
- 旧路径保留重定向：`/console/params → deploy`、`/console/instances → machines`、`/console/sessions → deploy`、`/console/pipelines → templates?tab=pipeline`（管线管理已下线）。
- 页面按 `meta.navGroup/navKey/navIcon/navOrder` 生成侧栏导航；`hidden` 页面不显示但可直达。

### 6.2 前端数据流

```mermaid
flowchart LR
    V["View 组件"] --> S["Pinia store"]
    S --> A["src/api client<br/>fetch + Bearer + envelope"]
    A --> B["console /api/v1"]
    B --> A
    A --> S
    S --> V
    V --> C["组件/composables<br/>表单、弹窗、图表、轮询/SSE"]
```

- API client 统一解包 `code/message/data`，错误展示 `message` 与 `requestId`。
- 登录态存于 `stores/auth`，路由守卫与 API 拦截共用；权限工具镜像后端权限码。
- 管线/模板编辑器维护 `document/baseVersion/draftRevision`，保存冲突时提示重新加载；模板工作台通过 bindings 接口一次取齐全局/模型/服务绑定与推荐值。
- `[新增-2026-12-17]` 模型选择组件展示五维能力徽标与禁用原因；参数面板按能力分组动态渲染音色/情感/语言/方言/语速控件并支持“恢复模型默认值”；预览面板展示当前组合摘要与校验错误；模型详情页能力说明由元数据自动生成。

## 7. 非功能设计

### 7.1 配置优先级

- 控制台配置：`DB cfg_config` > 环境变量默认值；读取失败或非法值回退 env；连接串、密钥保持 env。
- 参数目录：数据库 `meta_catalog_entry` 为运行时唯一来源，启动 fail-closed；`catalog_service` 与 `_schema` 均有进程内 TTL 缓存，CRUD 后主动失效。
- 机器配置：`cfg_profile_doc` 基底 + `cfg_machine_draft` 覆盖；profile 解析顺序 `machine.profile → cluster.baseline_profile → prod`。

### 7.2 并发与一致性

- 管线文档：`baseVersion` 检测 live 变更，`draftRevision` CAS 防止并发保存覆盖；模板更新使用 `revision`。
- 配置版本：`cfg_agent_config_version` 主键 `(machine_id, config_version)`，每机保留最近 5 版；etag 基于 yaml+env 内容寻址。
- 注册表同步：多机上报采用保守合并，冲突记录 drift 不自动选赢家；`managed_*` 字段由人工维护。
- 命令队列：同机同类型未完成任务拒绝重复下发（409 `command_in_flight`）。

### 7.3 安全设计

- JWT 管理面与 machine token 分离；agent 端点通过 token 映射 `machine_id`，请求体/query 中的 `machine_id` 只做一致性校验。
- 密码 bcrypt；API key 等敏感字段 `EncryptedString` 存储，供应商接口返回掩码；agent 上报实际值过滤密钥键。
- 安全响应头中间件统一 CSP/上传大小限制；错误体不回显输入值；审计记录 actor/role/action/profile/request\_id。

### 7.4 已知问题与优化入口

以下结构性问题和改造方案已在专门文档中详述，架构演进时优先处理：

1. `pipe_pipeline.document` 与 `cfg_profile_doc.document` 双源未同步 → [优化 P0-1](./console-optimization-proposals.md#1-p0-1消除编辑态与运行时配置双源)
2. `mdl_backend.param_schema` 与 `meta_catalog_entry` 元数据双源 → [优化 P0-2](./console-optimization-proposals.md#2-p0-2统一参数元数据双源)
3. effect 枚举、可空 backend 唯一索引、FK SET NULL/NOT NULL 冲突、服务参数无 revision → [优化 P0-3](./console-optimization-proposals.md#3-p0-3修复约束与枚举不一致)
4. `apply_draft` 不复制模型/服务绑定 → [优化 P1-1](./console-optimization-proposals.md#4-p1-1完善模板应用到草稿的绑定复制)
5. 服务/全局参数元数据硬编码、backend 标识不统一、模板参数双写、N+1 查询、两套模板并存 → 见 [console-engine-modeling-assessment.md](./console-engine-modeling-assessment.md) 与 [console-optimization-proposals.md](./console-optimization-proposals.md)
6. 模型能力元数据（音色/情感/语言/方言/语速）全链路设计 → [model-metadata-extension-design.md](./model-metadata-extension-design.md)

## 8. 附录：路由注册顺序

`core/router_registry.py` 是唯一路由注册入口，顺序约束：

1. `health/auth/catalog/meta_catalog/cfg_profiles`；
2. `pipe_templates` **先于** `pipe_pipeline`（避免 `/pipeline/templates/validate` 被 `/pipeline/{profile}/validate` 吞掉）；
3. 实例、集群、配置、agent、机器管理面；
4. 运行态、音色、会话、状态、参数模板、模型/后端/供应商/服务、工具、智能设置、前台设置、会话记录、观测/审计/回调/实时转写；
5. demo 匿名路由；
6. `/v1` 实时与音频反代；
7. 最后 `mount_spa` 挂载 SPA catch-all。

> 新增路由必须注册在 SPA catch-all 之前，并避免与 `/pipeline/{profile}` 等路径参数路由产生前缀冲突。
