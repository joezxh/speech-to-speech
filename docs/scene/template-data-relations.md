# 模板数据关系：模板 → 全局参数 / 模型参数 / 服务参数

> 覆盖表：`pipe_pipeline`（`is_template=true` 模板行与 `is_template=false` profile 行）、`pipe_pipeline_model`、`pipe_pipeline_service`、`cfg_template`。  
> 代码依据：[pipe_pipeline.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/pipe_pipeline.py)、[pipe_binding.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/pipe_binding.py)、[cfg_template.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/cfg_template.py)、[pipe_template_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/pipe_template_service.py)、[pipe_binding_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/pipe_binding_service.py)、[cfg_template_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/cfg_template_service.py)。

## 1. 两套模板体系

| 维度 | 管线模板 `pipe_pipeline(is_template=true)` | 参数模板 `cfg_template` |
|---|---|---|
| 存储 | 与 profile 管线同表；模板行 `profile=NULL`，`template_id=NULL` | 独立表 |
| 内容 | 完整 PipelineSpec v2 `document` + 模型/服务绑定表 | `fields_json` 字段快照（key/value/patch/source/hot） |
| 关联 | `pipe_pipeline_model`、`pipe_pipeline_service` | 无关联表，字段 key 软关联参数目录 |
| 生命周期 | `revision` CAS、引用守卫、另存为模板、用作草稿 | name 唯一、status、effect=runtime/restart |
| 参数分类 | 全局参数按 `GLOBALS.group`；模型参数按 backend/schema；服务参数按 `SERVICE_PRESETS` | 按 `effect`（runtime/restart）与 `scene` 分类 |
| 主要用途 | 模板工作台、按块绑定模型/服务、推荐参数、应用到 profile 草稿 | 参数模板管理页、字段快照与热更 patch |

## 2. 模板总关系图

```mermaid
erDiagram
    pipe_pipeline ||..o{ pipe_pipeline : "template_id 软关联 模板行 id"
    pipe_pipeline ||--o{ pipe_pipeline_model : "id -> pipeline_id (FK CASCADE)"
    pipe_pipeline ||--o{ pipe_pipeline_service : "id -> pipeline_id (FK CASCADE)"
    pipe_pipeline_model }o--|| mdl_card : "model_id -> model_id (FK SET NULL)"
    pipe_pipeline_service }o--|| mdl_service : "service_id -> service_id (FK SET NULL)"
    pipe_pipeline_model }o..|| mdl_backend : "kind+backend -> backend_name 软关联"
    cfg_template ||..o{ meta_catalog_entry : "fields_json.key -> stage.name 软关联"

    pipe_pipeline {
        int id PK
        string name UK
        bool is_template
        string profile UK "模板行为 NULL"
        int template_id "非模板行来源模板"
        string scene
        int revision
        json document
    }
    pipe_pipeline_model {
        int id PK
        int pipeline_id FK
        string block_id UK
        string kind
        string backend_name
        string model_id
        json params
        json recommended
        string status
    }
    pipe_pipeline_service {
        int id PK
        int pipeline_id FK
        string target UK
        string service_id
        json params
        json recommended
    }
    mdl_card {
        int id PK
        string model_id UK
        string kind
        json kinds
        string backend_name
        json default_load_params
        float min_vram_gb
    }
    mdl_service {
        int id PK
        string service_id UK
        string kind
        string engine
        string machine_id
    }
    mdl_backend {
        int id PK
        string backend_name UK
        string kind
        json param_schema
    }
    cfg_template {
        int id PK
        string name UK
        string effect
        string platform
        string status
        string scene
        float min_vram_gb
        json fields_json
    }
    meta_catalog_entry {
        int id PK
        string stage
        string backend
        string name
        string param_type
        string effect
        string exposure
        string scope
    }
```

## 3. 链路 ①：模板 → pipeline → 全局参数值

### 3.1 关系与路径

全局参数没有独立表，值存放在 `pipe_pipeline.document` 中，由 `GLOBALS` 定义路径：

| 全局参数 | group | document 路径 | 类型 | 默认值 | 说明 |
|---|---|---|---|---|---|
| `log_level` | process | `runtime.log_level` | string | `info` | 进程日志级别 |
| `log_transcripts` | process | `runtime.log_transcripts` | bool | `false` | 记录转写日志 |
| `torch_num_threads` | process | `runtime.torch_num_threads` | int | `null` | 线程数 |
| `host` | server | `runtime.server.host` | string | `0.0.0.0` | 服务监听地址 |
| `port` | server | `runtime.server.port` | int | `8765` | 服务端口 |
| `livekit_worker` | worker | `runtime.livekit_worker.enabled` | bool | `false` | LiveKit worker |
| `num_pipelines` | instances | `pipelines.<first>.num_pipelines` | int | `1` | 实例数；推荐值按显存预算计算 |
| `device` | pipeline | `pipelines.<first>.options.device` | string | `null` | 设备 |
| `enable_live_transcription` | pipeline | `pipelines.<first>.options.enable_live_transcription` | bool | `true` | 实时转写 |
| `live_transcription_update_interval` | pipeline | `pipelines.<first>.options.live_transcription_update_interval` | float | `0.5` | 转写更新间隔 |
| `enable_llm_proxy` | pipeline | `pipelines.<first>.options.enable_llm_proxy` | bool | `false` | LLM 代理 |
| `llm_proxy_connect_timeout_s` | pipeline | `pipelines.<first>.options.llm_proxy_connect_timeout_s` | float | `10` | 代理连接超时 |
| `detect_llm_output_language` | pipeline | `pipelines.<first>.options.detect_llm_output_language` | bool | `false` | 输出语言检测 |

> `*` 路径解析为 `document.pipelines` 的第一个 key（`_first_pipeline`）。

### 3.2 全局参数数据流

```mermaid
flowchart TD
    T["pipe_pipeline 模板行<br/>is_template=true"] --> D["document JSON"]
    D --> P1["runtime.*<br/>group=process/server/worker"]
    D --> P2["pipelines.<first>.options.*<br/>group=pipeline"]
    D --> P3["pipelines.<first>.num_pipelines<br/>group=instances"]
    G["GLOBALS 目录<br/>key/group/path/type/default/recommended"] --> B["get_bindings"]
    P1 --> B
    P2 --> B
    P3 --> B
    B --> O["输出 globals[]<br/>current / recommended / off / effect"]
    O --> A["apply_recommended(ctx=global:*)"]
    A --> R["回写 document 路径<br/>revision += 1"]
    R --> D
```

### 3.3 偏离与推荐规则

- `get_bindings` 对每个全局参数取 `current = _path_get(doc, path)`、`recommended = _global_reco(...)`，比较 JSON 等价后设置 `off`。
- `num_pipelines` 的推荐值：`vram_total = Σ(已绑定模型卡 min_vram_gb)`，若 `vram_total > 0`，推荐 `max(1, floor(80 * 0.85 / vram_total))`；否则用固定推荐值 `1`。
- `apply_recommended("global:*")` 只覆盖与推荐值不一致的字段，写入 document 后 `revision += 1`，并调用 `sync_bindings` 重建绑定镜像。

## 4. 链路 ②：模板 → 关联模型 → 模型参数值

### 4.1 关系说明

- `pipe_pipeline_model` 按 `(pipeline_id, block_id)` 唯一，`block_id` 指向模板 `document.blocks.<block_id>`。
- 绑定写入 `put_model_binding` 时：
  1. 校验 `model_id` 存在且 `mdl_card.backend_name == f"{kind}.{backend}"`；
  2. 将 `params` 回写到 `document.blocks.<block_id>.settings`；
  3. `revision += 1`；
  4. 更新 `pipe_pipeline_model.params`（镜像）和 `recommended`（推荐快照）。
- `sync_bindings` 在模板创建/更新时按 document 的 blocks 重建绑定行；如果已有 `model_id` 但卡片 backend 不再匹配，则清空 `model_id`。

### 4.2 模型参数数据流（含提示词字段）

```mermaid
flowchart LR
    T["pipe_pipeline 模板行"] --> B["document.blocks.<block_id><br/>kind / backend / settings"]
    B --> M["pipe_pipeline_model<br/>block_id / kind / backend_name / model_id / params / recommended"]
    M --> C["mdl_card<br/>model_id / kind / kinds / backend_name / default_load_params / min_vram_gb"]
    C --> K["mdl_backend.param_schema<br/>反射自 config_type"]
    K --> S["meta_catalog_entry<br/>stage + backend + name"]
    M --> R["_model_reco<br/>backend schema default ∪ model default_load_params ∪ MODEL_PRESETS"]
    R --> M
    B --> P["提示词字段示例<br/>llm.init_chat_prompt<br/>llm.instructions<br/>tts.*_instructions"]
    P --> M
```

### 4.3 参数分类与提示词字段

模型参数按以下维度分类：

1. **阶段/块类型**：`blocks.<block_id>.kind`（vad/stt/llm/tts 等）与 `backend`；
2. **后端参数 schema**：`mdl_backend.param_schema`（key 为 `config_prefix.field`，含 type/default/choices/help）；
3. **参数目录**：`meta_catalog_entry.stage + backend + name` 提供 `param_type`、`effect`、`exposure`、`scope`、`risk` 等运维元数据；
4. **推荐来源**：`_model_reco` 按 `backend → MODEL_PRESETS / MODEL_ENV / default_load_params / schema default` 计算。

提示词类字段（当前均作为普通 backend settings/参数 key 存储）：

| 字段示例 | 所在 stage | 存储位置 | 参数分类/说明 |
|---|---|---|---|
| `init_chat_prompt` | `llm` | `blocks.<llm_block>.settings.init_chat_prompt` | 系统提示词；来自 `LanguageModelBaseArguments.init_chat_prompt`，`effect` 可能为 hot/both；模板中通过 `cfg_template.HOT_FIELDS["init_chat_prompt"] = "instructions"` 映射到 session.update |
| `instructions` | `client`/`llm` | `blocks.<llm_block>.settings.instructions` 或 client 配置 | 覆盖服务端提示词；`HOT_FIELDS["instructions"] = "instructions"` |
| `openai_tts_instructions` | `tts` | `blocks.<tts_block>.settings.openai_tts_instructions` | TTS 风格指令，来自 OpenAI-compatible TTS arguments |
| `instruct` / `tts_instruction` | `tts` | 各 TTS backend settings | 音色/风格指令；由 `PronunciationSupportMixin` 等混入类映射到原生字段 |

> 提示词字段目前没有独立的“提示词分类”元数据，仍依赖 `meta_catalog_entry` 的 stage/name 与 `HOT_FIELDS` 特判；建议在优化中增加 `category` 或 `role` 元数据字段。

### 4.4 模型能力元数据对模板参数的约束（2026-12-17 `[新增]`）

- 模板绑定模型时保存 `capability_snapshot` 与 `model_metadata_version`，避免模板离线预览时模型能力已变化。
- `put_model_binding` / `apply_recommended` / `apply_draft` 前调用 `capability_validator`，按模型五维能力校验参数：
  - 音色：`voice_id` 必须在模型可用音色集合，`voice_mode` 与参考音频互斥；
  - 情感：`emotion_mode=none` 禁止情感参数，`preset` 禁止强度，`reference` 禁止显式情感枚举；
  - 语言/方言：方言所属语言必须等于当前语言，`auto_detect=true` 与显式方言互斥；
  - 语速：值必须在 `min..max` 且对齐 `step`，与固定时长参数互斥。
- 默认值优先级：模板草稿值 > 模型能力默认值（按 language/dialect 覆盖）> `meta_catalog_entry` 默认值 > backend `param_schema` 默认值。
- 推荐值不兼容当前模型能力时，`apply_recommended` 过滤该推荐项并在响应 `skipped` 中说明原因，不静默覆盖。
- 模型能力更新导致绑定快照与当前元数据不一致时，绑定标记 `stale`，提示用户确认/重置，不自动修改用户参数。

> 字段、取值范围与完整互斥矩阵见 [model-metadata-extension-design.md](./model-metadata-extension-design.md)。

## 5. 链路 ③：模板 → 关联服务 → 服务参数值

### 5.1 关系说明

- `pipe_pipeline_service` 按 `(pipeline_id, target)` 唯一；`target` 取值为 `@process`、block id 或 node id。
- `service_id` 指向 `mdl_service.service_id`；`params` 是服务启动参数，**独立于 document**，不触发模板 `revision`。
- `get_bindings` 为每个 target 输出当前绑定服务、`params`、`recommended`、`offCount` 和候选服务 `candidates`。
- 候选服务匹配规则 `_service_matches_target`：
  - `@process`：`kind == "endpoint"` 且 `engine == "realtime"`；
  - block id：`svc.kind == block.kind`，或 `svc.kind == "endpoint"` 且 `svc.engine == block.backend`；
  - node id：按 `NODE_SERVICE_KINDS` 映射（`speaker_diarization → voiceprint`、`vision_captioner → ser`、`lipsync → endpoint/stv`）。

### 5.2 服务参数数据流

```mermaid
flowchart LR
    T["pipe_pipeline 模板行"] --> S["pipe_pipeline_service<br/>target / service_id / params / recommended"]
    S --> MS["mdl_service<br/>service_id / machine_id / kind / engine / reg_info"]
    MS --> SP["SERVICE_PRESETS<br/>(kind, engine) -> values + reason"]
    MS --> MD["mdl_deployment<br/>machine_id + model_card_id + service_id<br/>startup_params / agent_state"]
    SP --> R["_service_reco<br/>推荐参数"]
    R --> S
    T --> TARGET["target 解析<br/>@process / block_id / node_id"]
    TARGET --> S
```

## 6. 模板生命周期数据流

```mermaid
flowchart TD
    C["创建模板<br/>create_template"] --> N["normalize_document"]
    N --> DB["写入 pipe_pipeline<br/>is_template=true, profile=NULL, revision=1"]
    DB --> SB["sync_bindings<br/>按 blocks/nodes 重建绑定行"]
    U["更新模板<br/>update_template"] --> CAS{"revision 匹配?"}
    CAS -- 否 --> E1["409 revision_conflict"]
    CAS -- 是 --> DB2["更新 document / name / scene<br/>revision += 1"]
    DB2 --> SB
    MB["put_model_binding"] --> CAS2{"revision 匹配?"}
    CAS2 -- 是 --> DOC["回写 blocks.<id>.settings<br/>revision += 1"]
    DOC --> MIR["更新 pipe_pipeline_model.params/recommended"]
    SBV["put_service_binding"] --> SVC["更新 pipe_pipeline_service<br/>params/recommended（不递增 revision）"]
    AR["apply_recommended"] --> DOC2["global/model 回写 document<br/>revision += 1；service 仅改表"]
    AD["apply_draft(template, profile)"] --> P["复制 template.document 到 profile 行<br/>回填 template_id<br/>revision += 1"]
    AD -.->|"未复制"| BIND["未复制 pipe_pipeline_model / pipe_pipeline_service 行"]
    DEL["delete_template"] --> GUARD{"有非模板行 template_id 引用?"}
    GUARD -- 是 --> E2["409 template_in_use"]
    GUARD -- 否 --> DB3["删除绑定行并删除模板行"]
```

关键断点：`apply_draft` 只复制 `document` 和回填 `template_id`，不复制模型/服务绑定行及服务 `params`；如果模板依赖服务参数，应用后的 profile 行缺少对应数据。详见优化文档。

## 7. 实体字段定义

### 7.1 `pipe_pipeline`（模板行与 profile 行共用）

字段定义见 [cluster-pipeline-parameter-chain.md §6.5](./cluster-pipeline-parameter-chain.md#65-pipe_pipelinepipepipelinepipe_pipelinepy)。模板行约定：

- `is_template = true`；
- `profile = NULL`；
- `template_id = NULL`；
- `document` 为完整 v2 文档；
- `revision` 由模板更新/模型绑定/全局推荐递增。

### 7.2 `pipe_pipeline_model`

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK |
| `pipeline_id` | Integer | 否 | - | FK `pipe_pipeline.id`，`CASCADE` |
| `block_id` | String(64) | 否 | - | 联合唯一 `uq_pipe_pipeline_model_block(pipeline_id, block_id)`；指向 `document.blocks.<block_id>` |
| `kind` | String(16) | 否 | `""` | 块类型 |
| `backend_name` | String(128) | 否 | `""` | `kind.backend` |
| `model_id` | String(128) | 是 | NULL | FK `mdl_card.model_id`，`SET NULL` |
| `params` | JSON | 否 | `{}` | `document.blocks.<id>.settings` 镜像 |
| `recommended` | JSON | 否 | `{}` | 推荐参数快照 |
| `capability_snapshot` | JSON | 否 | `{}` | 绑定模型时的五维能力快照 `[新增]` |
| `model_metadata_version` | Integer | 否 | `0` | 绑定时的模型能力元数据版本 `[新增]` |
| `status` | String(16) | 否 | `"offline"` | online/offline |
| `updated_at` | DateTime(tz) | 否 | utcnow | 更新时间 |

### 7.3 `pipe_pipeline_service`

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK |
| `pipeline_id` | Integer | 否 | - | FK `pipe_pipeline.id`，`CASCADE` |
| `target` | String(128) | 否 | - | 联合唯一 `uq_pipe_pipeline_service_target(pipeline_id, target)`；`@process`/block/node |
| `service_id` | String(128) | 是 | NULL | FK `mdl_service.service_id`，`SET NULL` |
| `params` | JSON | 否 | `{}` | 服务启动参数（独立于 document） |
| `recommended` | JSON | 否 | `{}` | 服务推荐参数快照 |
| `updated_at` | DateTime(tz) | 否 | utcnow | 更新时间 |

### 7.4 `cfg_template`

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK |
| `name` | String(128) | 否 | - | 唯一约束 `uq_param_template_name` |
| `effect` | String(16) | 否 | `"runtime"` | runtime/restart |
| `platform` | String(16) | 否 | `"gpu"` | gpu/npu/amd/cpu |
| `status` | String(16) | 否 | `"draft"` | draft/review/published/archived |
| `scene` | String(32) | 否 | `""` | 绑定场景 key |
| `min_vram_gb` | Float | 是 | NULL | 最低显存 |
| `fields_json` | JSON | 否 | `[]` | 字段快照数组 |
| `description` | String(512) | 否 | `""` | 描述 |
| `created_by` / `updated_by` | String(64) | 否 | `""` | 创建/修改人 |
| `created_at` / `updated_at` | DateTime(tz) | 否 | utcnow | 时间戳 |

`fields_json` 元素结构（`CfgTemplateFieldIn` + `normalize_fields` 派生）：

```json
{
  "key": "<stage>.<name> 或 HOT_FIELDS 别名",
  "value": "字符串值",
  "patch": "session.update 路径或 YAML 键",
  "source": "目录 source_ref 或空",
  "hot": true
}
```

约束与校验：

- `key` 必须是参数目录 key 或 `HOT_FIELDS` 别名；目录不可用时 fail-closed（当前实现 `cfg_template_service._catalog_entries` 直接调用 `publish_flow_service.entries()`）。
- `value` 通过 `cfg_param_schema_service.validate_param` 校验类型与 choices。
- `hot` 判定：`key in HOT_FIELDS` 或目录 `effect in ("hot", "start+hot")`（注意与 `meta_catalog` 的 `both` 不一致）。
