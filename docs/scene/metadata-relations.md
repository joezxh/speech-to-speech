# 元数据关系：供应商 / 后端 / 模型 / 服务 / 全局参数

> 覆盖表：`mdl_provider`、`mdl_backend`、`mdl_card`、`mdl_service`、`mdl_deployment`、`meta_catalog_entry`、`meta_catalog_console_entry`。  
> 代码依据：[mdl_registry.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/mdl_registry.py)、[mdl_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/mdl_service.py)、[meta_catalog.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/meta_catalog.py)、[mdl_model_config_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/mdl_model_config_service.py)、[cfg_param_schema_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/cfg_param_schema_service.py)、[pipe_binding_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/pipe_binding_service.py)、[backend_registry.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/backend_registry.py)、[model_registry.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/model_registry.py)、[model_cards.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/pipeline/spec/model_cards.py)。

## 1. 链路 A：供应商 → 后端 → 模型注册 → 模型参数元数据

### 1.1 关系总图

```mermaid
erDiagram
    mdl_provider ||--o{ mdl_card : "provider_id -> provider_id (FK SET NULL)"
    mdl_backend ||--o{ mdl_card : "backend_name -> backend_name (FK SET NULL)"
    mdl_card ||--o{ mdl_deployment : "model_id -> model_card_id (FK CASCADE)"
    mdl_backend ||..o{ meta_catalog_entry : "stage+backend 短名/别名 软关联"
    mdl_card ||..o{ meta_catalog_entry : "kinds[] 与 stage 多阶段对应"
    mdl_backend ||..o{ mdl_card : "param_schema 与 default_load_params 校验"

    mdl_provider {
        int id PK
        string provider_id UK
        string name
        string type "self/openai/bailian/azure/anthropic/custom"
        string baseurl
        string apikey "加密存储"
        json retry_policy
        json extra_config
        string source
    }
    mdl_backend {
        int id PK
        string backend_name UK "kind.name"
        string kind "stt/llm/tts/vad"
        string config_prefix
        int vram_mb
        json capabilities
        string required_extra
        json param_schema
        string status
    }
    mdl_card {
        int id PK
        string model_id UK
        string name
        string kind
        json kinds "可多阶段"
        string provider_id FK
        string backend_name FK
        string repo_id
        string weight_format
        json default_load_params
        float min_vram_gb
        string deployment "local/cloud"
        string managed_status
    }
    meta_catalog_entry {
        int id PK
        string stage
        string backend "可空，短名或别名"
        string name
        string param_type
        string default_value
        json choices_json
        string effect
        string exposure
        string scope
        string source_ref
        bool is_deleted
    }
    mdl_deployment {
        int id PK
        string machine_id FK
        string model_card_id FK
        string service_id FK
        json startup_params
        string agent_state
    }
```

关系要点：

- `mdl_provider` 与 `mdl_backend` **没有直接外键**；二者都通过 `mdl_card` 被引用，形成“一个模型卡选择一个供应商、一个后端”的关联。
- `mdl_card.kinds` 是 JSON 数组，可包含多个 stage（例如同一模型同时用于 `stt` 和 `llm`），而 `meta_catalog_entry.stage` 是单值；模型可用参数需按 `kinds` 中每个 stage 分别取目录。
- `mdl_backend.backend_name` 是 `kind.name`（如 `llm.chat-completions`）；`meta_catalog_entry.backend` 是短名/别名（如 `chat-completions`、`openai_compatible`、`voxcpm2`），二者通过业务层 `normalize_backend_key` / `BACKEND_ALIASES` 对齐，**没有数据库 FK**。

### 1.2 模型参数解析流程

```mermaid
flowchart LR
    A["引擎 BackendSpec<br/>config_type"] --> B["pipeline/spec/model_cards.py<br/>param_schema_for(config_type, prefix)"]
    B --> C["agent 上报 / 种子同步<br/>mdl_backend.param_schema"]
    D["引擎 ModelCard<br/>default_load_params"] --> E["mdl_card.default_load_params"]
    C --> F["mdl_model_config_service<br/>_catalog_entries(stage, backend)"]
    E --> F
    G["meta_catalog_entry<br/>stage + backend + name"] --> F
    F --> H["合并：共享参数 + 当前后端参数<br/>目录缺失时用 param_schema 补 synthetic 参数"]
    H --> I["_resolve_defaults<br/>backend/model_name/base_url/api_key 等默认值"]
    I --> J["GET /models/{model_id}/config-params<br/>返回 params + defaults"]
```

参数来源优先级（[mdl_model_config_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/mdl_model_config_service.py)）：

1. 目录 `meta_catalog_entry` 按 `stage` + `backend`（共享 `backend=NULL` + 当前后端专属）提供完整参数描述；
2. `mdl_backend.param_schema` 对目录缺项做兜底补齐（`_synthetic_param`）；
3. 默认值优先取模型卡 `default_load_params`，其次供应商 `baseurl/apikey`，再其次 backend schema 的 `default`，最后目录默认值。

### 1.3 引擎侧生成机制

- [backend_registry.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/backend_registry.py) 的 `BackendSpec` 包含 `name`、`kind`、`config_type`、`create_handler` 等字段。
- [model_cards.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/pipeline/spec/model_cards.py) 的 `param_schema_for` 遍历 `config_type` 的 dataclass 字段，生成 `{type, default, help?, choices?}`，key 为 `config_prefix.field`。
- [model_registry.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/model_registry.py) 的 `ModelRegistry.bind` / `validate` 校验：
  - 卡片引用的 backend 必须存在；
  - `card.kind` 必须等于 backend 的 kind；
  - `default_load_params` 的键必须属于 backend `config_type` 字段集合。

### 1.4 实体字段定义

#### `mdl_provider`（`MdlProvider`，[mdl_registry.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/mdl_registry.py)）

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK |
| `provider_id` | String(64) | 否 | - | 唯一约束 `uq_mdl_provider_id` |
| `name` | String(128) | 否 | `""` | 显示名 |
| `type` | String(32) | 否 | `"self"` | self/openai/bailian/azure/anthropic/custom |
| `apikey` | EncryptedString(2048) | 是 | NULL | 加密存储 |
| `baseurl` | String(512) | 是 | NULL | API 基础地址 |
| `timeout_sec` | Float | 是 | NULL | 请求超时 |
| `retry_policy` | JSON | 否 | `{}` | 重试策略 |
| `extra_config` | JSON | 否 | `{}` | 扩展配置 |
| `notes` | String(1024) | 否 | `""` | 备注 |
| `source` | String(32) | 否 | `"builtin_seed"` | 数据来源 |
| `created_at` / `updated_at` | DateTime(tz) | 否 | utcnow | 时间戳 |

#### `mdl_backend`（`MdlBackend`，[mdl_registry.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/mdl_registry.py)）

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK |
| `backend_name` | String(128) | 否 | - | 唯一约束 `uq_model_backend_name`；格式 `kind.name` |
| `kind` | String(16) | 否 | `""` | stt/llm/tts/vad |
| `config_prefix` | String(64) | 否 | `""` | 参数命名空间前缀 |
| `vram_mb` | Integer | 是 | NULL | 显存估算 |
| `capabilities` | JSON | 否 | `{}` | 能力标签 |
| `required_extra` | String(64) | 是 | NULL | 可选依赖组 |
| `param_schema` | JSON | 否 | `{}` | 反射生成的参数 schema |
| `source` | String(32) | 否 | `"builtin_seed"` | 数据来源 |
| `synced_at` | DateTime(tz) | 是 | NULL | 同步时间 |
| `display_name` | String(128) | 否 | `""` | 显示名 |
| `description` | String(512) | 否 | `""` | 描述 |
| `notes` | String(1024) | 否 | `""` | 备注 |
| `status` | String(16) | 否 | `"implemented"` | implemented/planned/deprecated |
| `doc_url` | String(512) | 是 | NULL | 文档地址 |

#### `mdl_card`（`MdlCard`，[mdl_registry.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/mdl_registry.py)）

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK |
| `model_id` | String(128) | 否 | - | 唯一约束 `uq_model_card_id` |
| `name` | String(128) | 否 | `""` | 显示名 |
| `kind` | String(16) | 否 | `""` | 主阶段 |
| `kinds` | JSON | 否 | `[]` | 多阶段列表 |
| `metadata_schema_version` | Integer | 否 | `1` | 能力元数据 schema 版本 `[新增]` |
| `voice_capabilities` | JSON | 否 | `{}` | 音色能力：`supported/modes/default_mode/default_voice_id/voice_ids/allow_user_voice/...` `[新增]` |
| `emotion_capabilities` | JSON | 否 | `{}` | 情感能力：`supported/modes/default_mode/emotions/default_emotion/intensity/param_key/...` `[新增]` |
| `language_capabilities` | JSON | 否 | `{}` | 语言能力：`supported/default_language/languages/auto_detect/code_standard` `[新增]` |
| `dialect_capabilities` | JSON | 否 | `{}` | 方言能力：`supported/default_dialect/dialects[{code,label,language}]` `[新增]` |
| `speed_capabilities` | JSON | 否 | `{}` | 语速能力：`supported/default/min/max/step/unit/param_key/affects_pitch` `[新增]` |
| `capability_source` | String(32) | 否 | `"derived"` | `builtin_seed/agent_report/manual/derived` `[新增]` |
| `capability_updated_at` | DateTime(tz) | 是 | NULL | 能力元数据更新时间 `[新增]` |
| `version` | String(64) | 否 | `""` | 模型版本 |
| `provider_id` | String(64) | 是 | NULL | FK `mdl_provider.provider_id`，`SET NULL` |
| `repo_id` | String(255) | 是 | NULL | 仓库标识 |
| `backend_name` | String(128) | 否 | `""` | FK `mdl_backend.backend_name`，`SET NULL`（**与非空冲突，见优化文档**） |
| `weight_format` | String(32) | 否 | `""` | 权重格式 |
| `default_load_params` | JSON | 否 | `{}` | 默认加载参数 |
| `min_vram_gb` | Float | 是 | NULL | 最低显存 |
| `license` | String(64) | 是 | NULL | 许可证 |
| `status` | String(16) | 否 | `"available"` | available/planned/deprecated |
| `notes` | String(2048) | 否 | `""` | 备注 |
| `model_names` | String(2048) | 否 | `""` | 云端模型名列表（分号分隔） |
| `model_file_names` | String(512) | 否 | `""` | 本地文件/目录别名 |
| `deployment` | String(16) | 否 | `"local"` | local/cloud |
| `managed_status` | String(16) | 否 | `"enabled"` | enabled/disabled |
| `managed_notes` | String(512) | 否 | `""` | 管理备注 |
| `service_tags` | JSON | 否 | `[]` | 服务标签 |
| `source` | String(32) | 否 | `"builtin_seed"` | 数据来源 |
| `synced_at` | DateTime(tz) | 是 | NULL | 同步时间 |
| `created_at` / `updated_at` | DateTime(tz) | 否 | utcnow | 时间戳 |

#### `meta_catalog_entry`（`MetaCatalogEntry`，[meta_catalog.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/meta_catalog.py)）

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK |
| `catalog_version` | String(32) | 否 | `"s2s-parameter-catalog-v1"` | 目录版本 |
| `stage` | String(32) | 否 | - | 参数阶段；索引 |
| `backend` | String(64) | 是 | NULL | 后端短名/别名；NULL 表示通用；索引 |
| `name` | String(128) | 否 | - | 参数名；业务 key = `stage.name` |
| `param_type` | String(16) | 否 | - | string/integer/float/boolean/array/object/fixed/list |
| `default_value` | Text | 是 | NULL | 默认值（字符串形式） |
| `choices_json` | JSON | 否 | `[]` | 取值域 |
| `is_required` | Boolean | 否 | `false` | 是否必填 |
| `source_priority` | JSON | 否 | `[]` | 值来源优先级 |
| `effect` | String(16) | 否 | - | startup/hot/both（与模板服务 `start+hot` 不一致） |
| `exposure` | String(16) | 否 | - | basic/advanced/expert/ops；索引 |
| `impact` | String(32) | 否 | `""` | 影响范围 |
| `change_cost` | String(32) | 否 | `""` | 变更成本 |
| `risk` | Text | 是 | NULL | 风险说明 |
| `source_ref` | String(255) | 否 | `""` | 代码锚点 |
| `what` | String(255) | 否 | `""` | 面向人的说明 |
| `scope` | String(32) | 否 | `""` | global/pipeline/model/service |
| `capability_key` | String(32) | 是 | NULL | 能力维度：voice/emotion/language/dialect/speed/general `[新增]` |
| `value_source` | String(32) | 否 | `"static"` | static/choices/voice_registry/model_metadata `[新增]` |
| `depends_on` | JSON | 否 | `[]` | 字段依赖数组 `{key, operator, values}` `[新增]` |
| `mutex_group` | String(64) | 是 | NULL | 互斥组名 `[新增]` |
| `default_policy` | String(32) | 否 | `"model_then_catalog"` | model_first/catalog_first/model_only `[新增]` |
| `unit` | String(16) | 是 | NULL | 单位（语速为 x） `[新增]` |
| `step` | Float | 是 | NULL | 数值步长 `[新增]` |
| `ui_group` | String(32) | 是 | NULL | 参数面板分组 `[新增]` |
| `capability_order` | Integer | 否 | `0` | 同组展示顺序 `[新增]` |
| `product_baseline` | JSON | 是 | NULL | 产品基线 |
| `anchor` | String(255) | 否 | `""` | 锚点别名 |
| `generated_from` | String(64) | 否 | `""` | 生成来源 |
| `generated_at` | String(16) | 否 | `""` | 生成时间 |
| `created_at` / `updated_at` | DateTime(tz) | 否 | utcnow | 时间戳 |
| `is_deleted` | Boolean | 否 | `false` | 软删标记 |
| `deleted_at` | DateTime(tz) | 是 | NULL | 软删时间 |

约束：部分唯一索引 `uq_meta_catalog_entry_stage_backend_name(stage, backend, name) WHERE is_deleted = FALSE`；由于 `backend` 可空，`backend IS NULL` 的通用参数在 PostgreSQL/SQLite 中不参与唯一比较，存在重复风险（见优化文档）。

#### `meta_catalog_console_entry`（`MetaCatalogConsoleEntry`，[meta_catalog.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/meta_catalog.py)）

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK |
| `catalog_version` | String(32) | 否 | `"s2s-parameter-catalog-v1"` | 目录版本 |
| `stage` | String(32) | 否 | - | 控制台配置阶段；索引 |
| `name` | String(128) | 否 | - | 配置项名 |
| `env_name` | String(64) | 否 | - | 环境变量名；索引 |
| `param_type` | String(16) | 否 | - | 类型 |
| `choices_json` | JSON | 否 | `[]` | 取值域 |
| `minimum` / `maximum` | Float | 是 | NULL | 数值范围 |
| `is_required` | Boolean | 否 | `false` | 是否必填 |
| `source_priority` | JSON | 否 | `[]` | 来源优先级 |
| `effect` | String(16) | 否 | - | startup/hot/both |
| `exposure` | String(16) | 否 | - | 可见性分层 |
| `impact` | String(32) | 否 | `""` | 影响范围 |
| `change_cost` | String(32) | 否 | `""` | 变更成本 |
| `risk` | Text | 是 | NULL | 风险 |
| `source_ref` | String(255) | 否 | `""` | 代码锚点 |
| `what` | String(255) | 否 | `""` | 说明 |
| `created_at` / `updated_at` | DateTime(tz) | 否 | utcnow | 时间戳 |
| `is_deleted` / `deleted_at` | Boolean / DateTime | 否 / 是 | `false` / NULL | 软删 |

约束：部分唯一索引 `uq_meta_catalog_console_entry_stage_name(stage, name) WHERE is_deleted = FALSE`。

### 1.5 模型能力元数据扩展关系（2026-12-17）

`[新增]` `mdl_card` 的五维能力字段是模型能力声明的事实源，`meta_catalog_entry.capability_key` 将参数与能力维度关联；`mdl_card_voice`（可选）保存音色级语言/方言/情感能力。关系如下：

```mermaid
erDiagram
    mdl_card ||--o{ mdl_card_voice : "model_id -> model_id (FK CASCADE)"
    bas_voice ||..o{ mdl_card_voice : "voice_id 软关联"
    mdl_card ||..o{ meta_catalog_entry : "capability_key 关联能力维度"
    mdl_card ||..o{ pipe_pipeline_model : "model_id FK + capability_snapshot"

    mdl_card {
        int id PK
        string model_id UK
        json kinds
        string backend_name
        int metadata_schema_version
        json voice_capabilities
        json emotion_capabilities
        json language_capabilities
        json dialect_capabilities
        json speed_capabilities
    }
    mdl_card_voice {
        int id PK
        string model_id FK
        string voice_id
        string mode
        bool is_default
        json languages
        json dialects
        json emotion_modes
    }
    meta_catalog_entry {
        int id PK
        string stage
        string backend
        string name
        string capability_key
        string value_source
        json depends_on
        string mutex_group
    }
    pipe_pipeline_model {
        int id PK
        int pipeline_id FK
        string block_id
        string model_id
        json params
        json capability_snapshot
        int model_metadata_version
    }
```

能力校验流程：

```mermaid
flowchart LR
    A["mdl_card 五维能力"] --> C["capability_validator"]
    B["meta_catalog_entry<br/>capability_key/depends_on/mutex_group"] --> C
    D["bas_voice / mdl_card_voice"] --> C
    E["模板/草稿 params"] --> C
    C --> F{"范围/依赖/互斥/音色可用性"}
    F -- 通过 --> G["保存/预览/渲染"]
    F -- 失败 --> H["400 + 字段级错误与修复建议"]
```

> 完整字段定义、取值范围、交互逻辑、互斥矩阵和默认值优先级见 [model-metadata-extension-design.md](./model-metadata-extension-design.md)。

## 2. 链路 B：服务 → 服务参数元数据

### 2.1 关系总图

```mermaid
erDiagram
    bas_machine ||--o{ mdl_service : "machine_id -> machine_id (FK SET NULL)"
    mdl_card ||--o{ mdl_service : "model_id -> model_card_id (FK SET NULL)"
    bas_machine ||--o{ mdl_deployment : "machine_id -> machine_id (FK CASCADE)"
    mdl_card ||--o{ mdl_deployment : "model_id -> model_card_id (FK CASCADE)"
    mdl_service ||--o{ mdl_deployment : "service_id -> service_id (FK CASCADE)"
    mdl_service ||--o{ pipe_pipeline_service : "service_id -> service_id (FK SET NULL)"
    mdl_service }o..|| service_presets : "kind+engine -> SERVICE_PRESETS 硬编码元数据"
    mdl_deployment }o..|| service_presets : "startup_params 实际值"

    mdl_service {
        int id PK
        string service_id UK
        string machine_id FK
        string kind "pipeline/llm/embed/jepa/video/endpoint/vad/stt/tts/ser/voiceprint 等"
        string engine
        int port
        string endpoint
        string state
        json reg_info
        string model_card_id FK
    }
    mdl_deployment {
        int id PK
        string machine_id FK
        string model_card_id FK
        string service_id FK
        json startup_params
        string agent_state
        datetime collected_at
        datetime verified_at
    }
    service_presets {
        string key "kind+engine"
        json values "推荐启动参数"
        string reason "default/latency/quality"
    }
```

### 2.2 服务参数元数据现状

- 服务本身没有独立的参数元数据表。当前“服务支持哪些参数”由三处信息拼出：
  1. `pipe_binding_service.SERVICE_PRESETS`：按 `(kind, engine)` 硬编码推荐值（如 `("endpoint", "realtime")`、`("vad", "firered")`、`("tts", "qwen3")`）；
  2. `mdl_service.reg_info`：agent 采集的服务注册原始信息（JSON，无固定 schema）；
  3. `mdl_deployment.startup_params`：agent 采集的生效启动参数（JSON，无固定 schema）。
- 服务绑定目标 `target` 的匹配规则（`pipe_binding_service._service_matches_target`）：
  - `target == "@process"`：要求 `svc.kind == "endpoint"` 且 `svc.engine == "realtime"`；
  - `target` 是 block id：要求 `svc.kind == block.kind`，或 `svc.kind == "endpoint"` 且 `svc.engine == block.backend`；
  - `target` 是 node id：按 `NODE_SERVICE_KINDS` 映射，如 `speaker_diarization → ("voiceprint", None)`、`vision_captioner → ("ser", None)`、`lipsync → ("endpoint", "stv")`。

### 2.3 实体字段定义

#### `mdl_service`（`MdlService`，[mdl_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/mdl_service.py)）

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK |
| `service_id` | String(128) | 否 | - | 唯一约束 `uq_service_registry_id` |
| `machine_id` | String(64) | 否 | `""` | FK `bas_machine.machine_id`，`SET NULL`（**与非空冲突，见优化文档**） |
| `kind` | String(32) | 否 | `"pipeline"` | 服务类型 |
| `engine` | String(64) | 否 | `""` | 引擎标识 |
| `port` | Integer | 是 | NULL | 端口 |
| `endpoint` | String(255) | 否 | `""` | 端点描述 |
| `state` | String(16) | 否 | `"registered"` | 注册状态 |
| `reg_info` | JSON | 否 | `{}` | 注册原始信息 |
| `model_card_id` | String(128) | 是 | NULL | FK `mdl_card.model_id`，`SET NULL` |
| `created_at` / `updated_at` | DateTime(tz) | 否 | utcnow | 时间戳 |

#### `mdl_deployment`（`MdlDeployment`，[mdl_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/mdl_service.py)）

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK |
| `machine_id` | String(64) | 否 | - | FK `bas_machine.machine_id`，`CASCADE` |
| `model_card_id` | String(128) | 否 | - | FK `mdl_card.model_id`，`CASCADE` |
| `service_id` | String(128) | 否 | - | FK `mdl_service.service_id`，`CASCADE` |
| `startup_params` | JSON | 否 | `{}` | agent 采集的生效启动参数 |
| `collected_at` | DateTime(tz) | 是 | NULL | 采集时间 |
| `agent_state` | String(16) | 否 | `"unregistered"` | agent 状态 |
| `verified_at` | DateTime(tz) | 是 | NULL | 验证时间 |

约束：唯一约束 `uq_model_deployment_triple(machine_id, model_card_id, service_id)`。

## 3. 全局参数元数据规则

### 3.1 现状定义

全局参数当前没有数据库元数据表，由 [pipe_binding_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/pipe_binding_service.py) 的 `GLOBALS` 列表定义，字段结构为：

| 字段 | 含义 |
|---|---|
| `key` | 全局参数名，如 `log_level`、`num_pipelines` |
| `group` | 展示分组：`process`、`server`、`worker`、`pipeline`、`instances` |
| `path` | 在 `pipe_pipeline.document` 中的 JSON 路径；`*` 解析为 `pipelines` 的第一个 key |
| `type` | `string`/`int`/`float`/`bool` |
| `choices` | 可选枚举 |
| `default` | 默认值 |
| `recommended` | 推荐值 |
| `effect` | 默认 `process` 或 `pipeline` |
| `compute` | 是否按显存预算动态计算推荐值（`num_pipelines`） |

### 3.2 全局参数关系图

```mermaid
flowchart LR
    A["pipe_pipeline.document<br/>模板行/非模板行"] --> B["runtime.log_level<br/>runtime.log_transcripts<br/>runtime.torch_num_threads"]
    A --> C["runtime.server.host / port"]
    A --> D["runtime.livekit_worker.enabled"]
    A --> E["pipelines.<first>.num_pipelines"]
    A --> F["pipelines.<first>.options.*<br/>device / enable_live_transcription / ..."]
    G["GLOBALS 硬编码目录<br/>key/group/path/type/default/recommended"] --> A
    G --> H["get_bindings<br/>current / recommended / off"]
    E --> I["_global_reco<br/>按 VRAM 预算计算 num_pipelines"]
    J["meta_catalog_entry<br/>stage=runtime/server/client 等"] -.-> G
    K["cfg_profile_doc.document"] -.-> A
```

### 3.3 参数分类口径

- **scope（使用范围）**由 [cfg_param_scope.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/cfg_param_scope.py) 解析：
  - 优先使用 `meta_catalog_entry.scope`（合法值 `global/pipeline/model/service`）；
  - 未填写时按 stage 推导：`llm/stt/tts/vad → model`，`runtime → pipeline`，`server → service`，其余 `global`。
- **group（全局参数展示分组）**来自 `GLOBALS`：`process`、`server`、`worker`、`pipeline`、`instances`。
- **stage** 来自 `meta_catalog_entry`：`llm/stt/tts/vad/runtime/server/client/deploy/env` 等。
- **effect**：`meta_catalog_entry` 当前定义 `startup/hot/both`；模板服务判断热更使用 `hot/start+hot`，两者不一致（见优化文档）。

## 4. 引擎侧元数据生成与校验

| 引擎模块 | 作用 | 对应 console 字段 |
|---|---|---|
| `backend_registry.BackendSpec` | 声明 backend 的 `config_type`、能力、显存估算、额外依赖 | `mdl_backend.kind/config_prefix/vram_mb/capabilities/required_extra` |
| `pipeline/spec/model_cards.param_schema_for` | 反射 dataclass 字段生成 `{type, default, help, choices}` | `mdl_backend.param_schema` |
| `model_registry.ModelCard` | 声明模型卡、默认加载参数、最小显存、许可证 | `mdl_card.*` |
| `model_registry.validate` | 校验模型卡 backend/kind/default_load_params 合法性 | 模型卡入库前的业务校验依据 |
| `arguments_classes` | 各 backend 的参数 dataclass 定义 | `meta_catalog_entry.source_ref` / `param_schema` 的源头 |

> 当前 `mdl_backend.param_schema` 与 `meta_catalog_entry` 都描述参数类型/默认值/choices，属于双源。优化方向见 [console-engine-modeling-assessment.md](./console-engine-modeling-assessment.md) 与 [console-optimization-proposals.md](./console-optimization-proposals.md)。
