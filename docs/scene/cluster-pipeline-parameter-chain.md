# 集群层级链路：集群 → 机器 → Pipeline → 模型/服务 → 参数值

> 覆盖表：`bas_cluster`、`bas_machine`、`bas_instance`、`ops_workload`、`pipe_pipeline`、`pipe_pipeline_model`、`pipe_pipeline_service`、`cfg_profile_doc`、`cfg_machine_draft`、`cfg_machine_value`、`cfg_agent_config_version`、`pipe_engine_snapshot`。  
> 代码依据：[bas_cluster.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/bas_cluster.py)、[bas_machine.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/bas_machine.py)、[bas_instance.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/bas_instance.py)、[pipe_pipeline.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/pipe_pipeline.py)、[pipe_binding.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/pipe_binding.py)、[cfg_profile_doc.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/cfg_profile_doc.py)、[cfg_machine_config.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/cfg_machine_config.py)、[agent_config_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/agent_config_service.py)、[pipe_binding_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/pipe_binding_service.py)。

## 1. 链路总览

```mermaid
erDiagram
    bas_cluster ||--o{ bas_machine : "cluster_id -> name (FK, RESTRICT)"
    bas_cluster ||--o{ bas_instance : "cluster_id -> name (FK, RESTRICT)"
    bas_machine ||--o{ bas_instance : "machine_id -> machine_id (FK, SET NULL)"
    bas_machine ||--o{ ops_workload : "machine_id -> machine_id (FK, CASCADE)"
    bas_machine }o..|| pipe_pipeline : "profile -> profile 软关联 非模板行"
    bas_machine }o..|| cfg_profile_doc : "profile 解析结果 -> profile 软关联"
    pipe_pipeline ||--o{ pipe_pipeline_model : "id -> pipeline_id (FK, CASCADE)"
    pipe_pipeline ||--o{ pipe_pipeline_service : "id -> pipeline_id (FK, CASCADE)"
    pipe_pipeline ||..o{ pipe_pipeline : "template_id 软关联模板行"
    pipe_pipeline_model }o--|| mdl_card : "model_id -> model_id (FK SET NULL)"
    pipe_pipeline_service }o--|| mdl_service : "service_id -> service_id (FK SET NULL)"

    bas_cluster {
        int id PK
        string name UK
        string baseline_profile
    }
    bas_machine {
        int id PK
        string machine_id UK
        string cluster_id FK
        string profile
    }
    bas_instance {
        int id PK
        string instance_id UK
        string cluster_id FK
        string machine_id FK
    }
    pipe_pipeline {
        int id PK
        string name UK
        string profile UK
        bool is_template
        int template_id
        json document
    }
    pipe_pipeline_model {
        int id PK
        int pipeline_id FK
        string block_id
        string model_id
        json params
        json recommended
    }
    pipe_pipeline_service {
        int id PK
        int pipeline_id FK
        string target
        string service_id
        json params
        json recommended
    }
    cfg_profile_doc {
        string profile PK
        json document
        json env
    }
```

## 2. 分图 1：集群与机器/实例层级

```mermaid
erDiagram
    bas_cluster ||--o{ bas_machine : "cluster_id -> name (FK RESTRICT)"
    bas_cluster ||--o{ bas_instance : "cluster_id -> name (FK RESTRICT)"
    bas_machine ||--o{ bas_instance : "machine_id -> machine_id (FK SET NULL)"
    bas_machine ||--o{ ops_workload : "machine_id -> machine_id (FK CASCADE)"

    bas_cluster {
        int id PK "自增主键"
        string name UK "集群名称，唯一约束 uq_param_cluster_name"
        string registry "负载均衡注册中心；空串=存量 default 集群"
        string baseline_profile "机器未指定 profile 时的回落基线"
        string policy "调度策略 least/rr/lat"
        string note "备注"
        datetime created_at
        datetime updated_at
        string updated_by
    }
    bas_machine {
        int id PK
        string machine_id UK "唯一约束 uq_param_machine_machine_id"
        string cluster_id FK "FK -> bas_cluster.name, RESTRICT"
        string profile "可空；空=回落集群 baseline_profile"
        string addr
        string role "agent/gateway/canary"
        string platform "gpu/npu/amd/cpu"
        string state "pending_register/ok/warn/draining/bad"
        string registry_mode "auto/manual"
        json agent_caps
        string token_hash UK "可空唯一"
        string register_code_hash UK "可空唯一"
        datetime last_seen_at
    }
    bas_instance {
        int id PK
        string instance_id UK
        string base_url
        int weight
        int max_sessions_hint
        json labels_json
        bool enabled
        bool drain_requested
        string cluster_id FK "FK -> bas_cluster.name, RESTRICT"
        string machine_id FK "FK -> bas_machine.machine_id, SET NULL"
    }
    ops_workload {
        int id PK
        string machine_id FK "FK -> bas_machine.machine_id, CASCADE"
        string kind
        string engine
        string model
        int port
        json params_json "agent 采集的 pipeline 模型与参数快照"
        string state
    }
```

关系说明：

- `bas_cluster.name` 是唯一身份键，不是 `id`；机器和实例都通过 `cluster_id` 引用它。
- `bas_machine.cluster_id` 非空且 `ON DELETE RESTRICT`：仍有机器挂载的集群不可删除。
- `bas_instance.machine_id` 可空且 `ON DELETE SET NULL`：机器删除后实例保留但变为“未绑定实例”。
- `ops_workload.machine_id` 级联删除，负载声明随机器生命周期结束。

## 3. 分图 2：机器 → profile → 管线/模板/参数载体

```mermaid
erDiagram
    bas_machine }o..|| pipe_pipeline : "profile 软关联 profile 行（is_template=false）"
    pipe_pipeline ||..o{ pipe_pipeline : "template_id 软关联模板行 id"
    pipe_pipeline ||--o{ pipe_pipeline_model : "pipeline_id FK CASCADE"
    pipe_pipeline ||--o{ pipe_pipeline_service : "pipeline_id FK CASCADE"
    pipe_pipeline_model }o--|| mdl_card : "model_id -> model_id (FK SET NULL)"
    pipe_pipeline_service }o--|| mdl_service : "service_id -> service_id (FK SET NULL)"
    bas_machine }o..|| cfg_profile_doc : "profile 解析结果软关联"

    pipe_pipeline {
        int id PK
        string name UK
        string profile UK "非模板行唯一，模板行 NULL"
        bool is_template "模板标记"
        int template_id "来源模板 id，软关联"
        string scene "模板场景标签"
        int schema_version
        int base_version
        int revision "乐观锁"
        json document "PipelineSpec v2 文档"
        json patch "扁平参数补丁"
    }
    pipe_pipeline_model {
        int id PK
        int pipeline_id FK
        string block_id "对应 document.blocks.<block_id>"
        string kind
        string backend_name "kind.backend"
        string model_id "可空，FK -> mdl_card.model_id (SET NULL)"
        json params "document.blocks.<id>.settings 镜像"
        json recommended "推荐参数快照"
        string status "online/offline"
    }
    pipe_pipeline_service {
        int id PK
        int pipeline_id FK
        string target "@process / block_id / node_id"
        string service_id "可空，FK -> mdl_service.service_id (SET NULL)"
        json params "服务参数（独立于 document）"
        json recommended "服务推荐参数快照"
    }
    cfg_profile_doc {
        string profile PK
        json document "完整 profile YAML 映射"
        json env "profile .env 键值"
        string source
        datetime updated_at
    }
```

关键语义：

- `bas_machine.profile` 为空时，`agent_config_service.resolve_machine_profile` 依次回落到 `bas_cluster.baseline_profile`，再回落到常量 `prod`。
- `pipe_pipeline.profile` 只在 `is_template=false` 行唯一；模板行 `profile` 恒为空。
- `pipe_pipeline_model.block_id` 和 `pipe_pipeline_service.target` 都不是数据库 FK：它们指向 `pipe_pipeline.document` JSON 中的 key，文档修改后由 `pipe_binding_service.sync_bindings` 重建/清理绑定行。
- `pipe_pipeline_model.params` 只是 `document.blocks.<block_id>.settings` 的镜像，单一事实源在文档；`pipe_pipeline_service.params` 则独立于文档保存，不触发文档 `revision`。

## 4. 分图 3：运行时配置下发与漂移

```mermaid
erDiagram
    cfg_profile_doc ||..o{ cfg_machine_draft : "profile -> 机器解析 profile；machine_id 覆盖"
    cfg_machine_draft }o..|| cfg_agent_config_version : "machine_id 草稿渲染为版本快照"
    cfg_agent_config_version ||..o{ cfg_machine_value : "machine_id + param_key 期望/实际比对"
    bas_machine ||--o{ cfg_machine_draft : "machine_id FK CASCADE"
    bas_machine ||--o{ cfg_machine_value : "machine_id FK CASCADE"
    bas_machine ||--o{ cfg_agent_config_version : "machine_id FK CASCADE"

    cfg_profile_doc {
        string profile PK "配置档名，如 prod/prod.local"
        json document "运行时 YAML 基底（唯一来源 DB）"
        json env "运行时 .env 基底"
    }
    cfg_machine_draft {
        int id PK
        string machine_id FK "FK -> bas_machine.machine_id, CASCADE"
        string param_key UK "与 machine_id 联合唯一"
        string value "待下发覆盖值（字符串）"
        string updated_by
        datetime updated_at
    }
    cfg_agent_config_version {
        string machine_id PK, FK "联合主键"
        int config_version PK "按机器递增"
        string yaml_hash "yaml+env 摘要；ack 成功加 ack: 前缀"
        text yaml_text "完整 YAML 快照"
        text env_text "完整 .env 快照"
        datetime rendered_at
    }
    cfg_machine_value {
        int id PK
        string machine_id FK "FK -> bas_machine.machine_id, CASCADE"
        string param_key UK "与 machine_id 联合唯一"
        string actual_value "机器上报实际值（密钥已过滤）"
        datetime observed_at
    }
```

数据流说明：

1. `agent_config_service.render_target` 按机器解析 profile，读取 `cfg_profile_doc` 作为基底，读取 `cfg_machine_draft` 作为按键覆盖 patch。
2. 通过 `renderer_service.split_patches` 区分 YAML 参数与 `.env` 绑定参数，分别渲染 `yaml_text` 与 `env_text`，写入新的 `cfg_agent_config_version`（每机保留最近 5 版）。
3. agent 拉取时携带 `If-None-Match`，内容未变返回 304；ack 成功后在 `yaml_hash` 前加 `ack:`，用于回滚目标识别。
4. agent 上报实际值后，`report_values` 过滤密钥键，与 `cfg_profile_doc` 中期望值比对得到 `drift_count`，并 upsert `cfg_machine_value`。

## 5. 端到端数据流

```mermaid
flowchart TD
    A["创建集群 bas_cluster<br/>name / baseline_profile"] --> B["机器建档 bas_machine<br/>cluster_id / profile"]
    B --> C{"解析生效 profile<br/>machine.profile -> cluster.baseline_profile -> prod"}
    C --> D["定位非模板管线行<br/>pipe_pipeline(is_template=false, profile)"]
    D --> E["编辑/模板应用 document<br/>blocks / pipelines / runtime / nodes"]
    E --> F["模型绑定 pipe_pipeline_model<br/>block_id / model_id / params"]
    E --> G["服务绑定 pipe_pipeline_service<br/>target / service_id / params"]
    F --> H["读取 cfg_profile_doc 基底<br/>profile.document / profile.env"]
    H --> I["叠加 cfg_machine_draft<br/>machine_id + param_key/value"]
    I --> J["render_target 生成版本<br/>cfg_agent_config_version.yaml_text/env_text"]
    J --> K["agent 拉取并 ack<br/>yaml_hash = ack:..."]
    K --> L["agent 上报实际值<br/>cfg_machine_value.actual_value"]
    L --> M["期望/实际漂移计算<br/>drift_count"]
    M --> N["机器总览/参数视图<br/>pipe_engine_snapshot + 下发状态"]
```

> 当前断点：`pipe_pipeline.document` 与 `cfg_profile_doc.document` 没有自动同步逻辑。编辑器/模板改的是 `pipe_pipeline.document`，而下发渲染读的是 `cfg_profile_doc`；详见 [console-engine-modeling-assessment.md](./console-engine-modeling-assessment.md) 与 [console-optimization-proposals.md](./console-optimization-proposals.md)。

## 6. 实体字段定义

### 6.1 `bas_cluster`（`BasCluster`，[bas_cluster.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/bas_cluster.py)）

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK |
| `name` | String(64) | 否 | - | 唯一约束 `uq_param_cluster_name`；被 `bas_machine.cluster_id`、`bas_instance.cluster_id` FK 引用 |
| `registry` | String(255) | 否 | `""` | 负载均衡注册中心；空串表示 default 集群 |
| `baseline_profile` | String(64) | 否 | `"prod"` | 机器未设置 profile 时的回落 profile |
| `policy` | String(16) | 否 | `"least"` | 调度策略 |
| `note` | String(255) | 否 | `""` | 备注 |
| `created_at` | DateTime(tz) | 否 | utcnow | 创建时间 |
| `updated_at` | DateTime(tz) | 否 | utcnow | 更新时间 |
| `updated_by` | String(64) | 否 | `""` | 最近修改人 |

### 6.2 `bas_machine`（`BasMachine`，[bas_machine.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/bas_machine.py)）

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK |
| `machine_id` | String(64) | 否 | - | 唯一约束 `uq_param_machine_machine_id` |
| `cluster_id` | String(64) | 否 | `""` | FK `bas_cluster.name`，`ondelete=RESTRICT`，索引 |
| `profile` | String(64) | 是 | NULL | 为空回落集群 `baseline_profile` |
| `addr` | String(255) | 否 | `""` | 机器地址 |
| `role` | String(16) | 否 | `"agent"` | agent/gateway/canary |
| `gpu` | String(64) | 否 | `""` | 显卡描述 |
| `gpu_total_gb` | Float | 是 | NULL | 显存总量 |
| `platform` | String(16) | 否 | `"gpu"` | gpu/npu/amd/cpu |
| `driver` | String(64) | 否 | `""` | 驱动/运行时描述 |
| `version` | String(64) | 否 | `""` | 部署版本 |
| `gpu_util_pct` | Integer | 是 | NULL | GPU 利用率 |
| `cpu_pct` | Float | 是 | NULL | CPU 利用率 |
| `load_avg` | JSON | 否 | `[]` | 1/5/15 分钟负载 |
| `mem_total_gb` | Float | 是 | NULL | 内存总量 |
| `mem_used_gb` | Float | 是 | NULL | 已用内存 |
| `mem_pct` | Float | 是 | NULL | 内存使用率 |
| `gpu_mem_used_gb` | Float | 是 | NULL | 卡已用显存 |
| `gpu_mem_total_gb` | Float | 是 | NULL | 卡显存总量 |
| `pipeline_vram_gb` | Float | 是 | NULL | pipeline 进程显存 |
| `collected_at` | String(40) | 否 | `""` | 资源采集时间字符串 |
| `deployment_json` | JSON | 否 | `{}` | 部署参数快照 |
| `state` | String(16) | 否 | `"pending_register"` | 机器状态 |
| `registry_mode` | String(16) | 否 | `"manual"` | auto/manual |
| `agent_version` | String(64) | 否 | `""` | agent 版本 |
| `protocol_version` | Integer | 否 | `1` | 心跳协议版本 |
| `agent_caps` | JSON | 否 | `[]` | 能力清单 |
| `token_hash` | String(64) | 是 | NULL | 唯一约束 `uq_param_machine_token_hash` |
| `register_code_hash` | String(64) | 是 | NULL | 唯一约束 `uq_param_machine_register_code_hash` |
| `last_seen_at` | DateTime(tz) | 是 | NULL | 最近心跳 |
| `created_by` | String(64) | 否 | `""` | 创建人 |
| `updated_by` | String(64) | 否 | `""` | 修改人 |
| `created_at` | DateTime(tz) | 否 | utcnow | 创建时间 |
| `updated_at` | DateTime(tz) | 否 | utcnow | 更新时间 |

### 6.3 `bas_instance`（`BasInstance`，[bas_instance.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/bas_instance.py)）

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK |
| `instance_id` | String(64) | 否 | - | 唯一约束 `uq_param_instance_instance_id` |
| `base_url` | String(255) | 否 | - | 实例端点 |
| `weight` | Integer | 否 | `1` | 调度权重 |
| `max_sessions_hint` | Integer | 是 | NULL | 声明容量，仅展示 |
| `labels_json` | JSON | 否 | `{}` | 标签 |
| `enabled` | Boolean | 否 | `true` | 是否参与调度 |
| `drain_requested` | Boolean | 否 | `false` | 期望排空状态 |
| `cluster_id` | String(64) | 否 | `"default"` | FK `bas_cluster.name`，`RESTRICT`，索引 |
| `machine_id` | String(64) | 是 | NULL | FK `bas_machine.machine_id`，`SET NULL` |
| `created_at` / `updated_at` | DateTime(tz) | 否 | utcnow | 时间戳 |
| `updated_by` | String(64) | 否 | `""` | 修改人 |

### 6.4 `ops_workload`（`OpsWorkload`，[bas_machine.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/bas_machine.py)）

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK |
| `machine_id` | String(64) | 否 | - | FK `bas_machine.machine_id`，`CASCADE`，索引 |
| `kind` | String(16) | 否 | `"pipeline"` | 负载类型 |
| `engine` | String(64) | 否 | `""` | 引擎 |
| `model` | String(512) | 否 | `""` | 模型名/路径 |
| `port` | Integer | 是 | NULL | 端口；upsert 业务键之一 |
| `listen_addr` / `public_addr` | String(64) | 否 | `""` | 监听/对外地址 |
| `vram_gb` | Float | 是 | NULL | 显存占用 |
| `health_path` | String(255) | 否 | `""` | 健康检查路径 |
| `health_interval_s` | Integer | 否 | `30` | 健康检查间隔 |
| `note` | String(255) | 否 | `""` | 备注 |
| `params_json` | JSON | 否 | `{}` | agent 采集的模型与参数快照 |
| `state` | String(16) | 否 | `""` | 负载状态 |
| `updated_at` | DateTime(tz) | 否 | utcnow | 更新时间 |

### 6.5 `pipe_pipeline`（`PipePipeline`，[pipe_pipeline.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/pipe_pipeline.py)）

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK；被绑定表 `pipeline_id` FK 引用 |
| `name` | String(128) | 否 | - | 唯一约束（`unique=True`） |
| `description` | String(500) | 是 | NULL | 描述 |
| `is_template` | Boolean | 否 | `false` | 模板行/非模板行区分 |
| `template_id` | Integer | 是 | NULL | 来源模板 id，**软关联** `pipe_pipeline.id`，无 FK |
| `profile` | String(64) | 是 | NULL | 非模板行唯一（`unique=True`）；模板行恒 NULL |
| `schema_version` | Integer | 否 | `2` | 文档 schema 版本 |
| `scene` | String(32) | 是 | NULL | 模板场景标签 |
| `base_version` | Integer | 是 | `0` | 基线版本 |
| `revision` | Integer | 否 | `1` | 乐观锁版本，编辑/绑定/应用推荐递增 |
| `document` | JSON | 是 | `{}` | 整份 PipelineSpec v2 文档 |
| `patch` | JSON | 否 | `{}` | 未提交扁平参数补丁 |
| `created_by` / `updated_by` | String(64) | 否 | `""` | 创建/修改人 |
| `created_at` / `updated_at` | DateTime(tz) | 否 | utcnow | 时间戳 |

### 6.6 `pipe_pipeline_model`（`PipePipelineModel`，[pipe_binding.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/pipe_binding.py)）

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK |
| `pipeline_id` | Integer | 否 | - | FK `pipe_pipeline.id`，`CASCADE` |
| `block_id` | String(64) | 否 | - | 与 `pipeline_id` 联合唯一 `uq_pipe_pipeline_model_block`；对应 `document.blocks.<block_id>` |
| `kind` | String(16) | 否 | `""` | stt/llm/tts/vad 等 |
| `backend_name` | String(128) | 否 | `""` | `kind.backend` 形式 |
| `model_id` | String(128) | 是 | NULL | FK `mdl_card.model_id`，`SET NULL` |
| `params` | JSON | 否 | `{}` | 文档 `settings` 的镜像 |
| `recommended` | JSON | 否 | `{}` | 推荐参数快照 |
| `capability_snapshot` | JSON | 否 | `{}` | 绑定模型时的五维能力快照 `[新增]` |
| `model_metadata_version` | Integer | 否 | `0` | 绑定时的模型能力元数据版本 `[新增]` |
| `status` | String(16) | 否 | `"offline"` | 环节连通状态 online/offline |
| `updated_at` | DateTime(tz) | 否 | utcnow | 更新时间 |

### 6.7 `pipe_pipeline_service`（`PipePipelineService`，[pipe_binding.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/pipe_binding.py)）

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK |
| `pipeline_id` | Integer | 否 | - | FK `pipe_pipeline.id`，`CASCADE` |
| `target` | String(128) | 否 | - | 与 `pipeline_id` 联合唯一 `uq_pipe_pipeline_service_target`；取值 `@process`/block_id/node_id |
| `service_id` | String(128) | 是 | NULL | FK `mdl_service.service_id`，`SET NULL` |
| `params` | JSON | 否 | `{}` | 服务参数（独立于 document） |
| `recommended` | JSON | 否 | `{}` | 服务推荐参数快照 |
| `updated_at` | DateTime(tz) | 否 | utcnow | 更新时间 |

### 6.8 `cfg_profile_doc`（`CfgProfileDoc`，[cfg_profile_doc.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/cfg_profile_doc.py)）

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `profile` | String(64) | 否 | - | PK，配置档名 |
| `document` | JSON | 否 | `{}` | 完整 YAML 文档映射 |
| `env` | JSON | 否 | `{}` | 基底 `.env` 键值 |
| `source` | String(255) | 否 | `""` | 导入来源 |
| `updated_at` | DateTime(tz) | 否 | utcnow | 更新时间 |

### 6.9 `cfg_machine_draft`（`CfgMachineDraft`，[cfg_machine_config.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/cfg_machine_config.py)）

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK |
| `machine_id` | String(64) | 否 | - | FK `bas_machine.machine_id`，`CASCADE`，索引 |
| `param_key` | String(128) | 否 | - | 与 `machine_id` 联合唯一 `uq_param_machine_draft_key` |
| `value` | String(1024) | 否 | `""` | 待下发覆盖值（字符串） |
| `updated_by` | String(64) | 否 | `""` | 修改人 |
| `updated_at` | DateTime(tz) | 否 | utcnow | 更新时间 |

### 6.10 `cfg_machine_value`（`CfgMachineValue`，[cfg_machine_config.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/cfg_machine_config.py)）

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK |
| `machine_id` | String(64) | 否 | - | FK `bas_machine.machine_id`，`CASCADE`，索引 |
| `param_key` | String(128) | 否 | - | 与 `machine_id` 联合唯一 `uq_param_machine_config_key` |
| `actual_value` | String(1024) | 否 | `""` | 机器上报实际值 |
| `observed_at` | DateTime(tz) | 否 | utcnow | 观测时间 |

### 6.11 `cfg_agent_config_version`（`CfgAgentConfigVersion`，[cfg_machine_config.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/cfg_machine_config.py)）

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `machine_id` | String(64) | 否 | - | 联合 PK；FK `bas_machine.machine_id`，`CASCADE` |
| `config_version` | Integer | 否 | - | 联合 PK；按机器递增 |
| `yaml_hash` | String(80) | 否 | `""` | YAML/env 摘要；ack 成功后前缀 `ack:` |
| `yaml_text` | Text | 否 | `""` | 完整 YAML 下发快照 |
| `env_text` | Text | 否 | `""` | 完整 `.env` 下发快照 |
| `rendered_at` | DateTime(tz) | 否 | utcnow | 渲染时间 |

### 6.12 `pipe_engine_snapshot`（`PipeEngineSnapshot`，[pipe_engine_snapshot.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/pipe_engine_snapshot.py)）

| 字段 | 类型 | 可空 | 默认值 | 约束/说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | 自增 | PK |
| `machine_id` | String(64) | 否 | - | 唯一约束 `uq_pipeline_snapshot_machine`；FK `bas_machine.machine_id`，`CASCADE` |
| `pipeline_version` | String(64) | 否 | `""` | 引擎版本 |
| `generated_at` | String(40) | 否 | `""` | 引擎导出时间 |
| `digest` | String(64) | 否 | `""` | 快照摘要 |
| `catalog` | JSON | 否 | `{}` | 模型/后端目录快照 |
| `graph` | JSON | 否 | `{}` | 运行图与校验结果 |
| `engine_info` | JSON | 否 | `{}` | 能力矩阵/实例池 |
| `payload_digest` | String(64) | 否 | `""` | 模型上报摘要 |
| `state` | String(16) | 否 | `"ok"` | ok/stale/error |
| `reported_at` | DateTime(tz) | 否 | utcnow | 上报时间 |
| `updated_at` | DateTime(tz) | 否 | utcnow | 更新时间 |

## 7. 参数值载体对照

| 阶段 | 载体表/字段 | 内容 | 单一事实源？ | 同步断点 |
|---|---|---|---|---|
| 模板/编辑态 | `pipe_pipeline.document`（`runtime.*`、`blocks.<id>.settings`、`pipelines.<profile>.options`、`models`、`nodes`） | 引擎 v2 完整文档 | 编辑态是 | 未自动同步到 `cfg_profile_doc` |
| 模板模型镜像 | `pipe_pipeline_model.params` / `recommended` | block settings 镜像与推荐快照 | 否，镜像 | 与 document 双写；recommended 可过期 |
| 模板服务参数 | `pipe_pipeline_service.params` / `recommended` | 服务启动参数 | 是（独立存储） | 不进入 document，不参与 revision |
| 运行时基底 | `cfg_profile_doc.document` / `env` | 完整 profile YAML 与 .env | 运行时是 | 与编辑态文档无同步 |
| 机器草稿 | `cfg_machine_draft.value` | 机器级参数覆盖 | 机器级期望 | 仅渲染时叠加 |
| 下发快照 | `cfg_agent_config_version.yaml_text` / `env_text` | 已渲染全文 | 下发历史 | 每机保留最近 5 版 |
| 机器实际值 | `cfg_machine_value.actual_value` | agent 上报实际值 | 实际态 | 密钥键被过滤 |
| 引擎运行快照 | `pipe_engine_snapshot.catalog/graph/engine_info` | 机器端采集的运行态 | 观测态 | 只读快照 |

## 8. 引擎侧对应关系

`[调整-2026-12-17]` 参数渲染前增加模型能力校验：`capability_validator` 依据 `mdl_card` 五维能力（音色/情感/语言/方言/语速）与 `meta_catalog_entry.capability_key/depends_on/mutex_group` 校验 `pipe_pipeline_model.params`、`cfg_machine_draft` 和最终渲染文档；模型不支持或互斥的组合在保存/渲染前返回 400，不进入 `cfg_agent_config_version`。模型能力字段与校验规则见 [model-metadata-extension-design.md](./model-metadata-extension-design.md)。

- `config.py:resolve_config` 将 `blocks.<block_id>.settings` 按 `BackendSpec.config_type` 校验，生成 `ResolvedStage(kind, backend, settings, selection)`；`pipelines.<name>.stages` 建立 stage → block_id 的映射。
- `config.py:validate_config` 要求 `blocks` 非空、`pipelines` 非空，且 `pipelines.<name>.stages` 恰好包含 `vad/stt/llm/tts`，并校验 block 的 `kind` 与引用一致。
- `config.py:_apply_model_overrides` 允许文档 `models.<model_id>.repo_id/default_load_params` 覆盖 `ModelCard`，但只生成 per-pipeline 卡片副本，不修改全局 registry。
- console 的 `pipe_pipeline_model.block_id`、`pipe_pipeline_service.target` 是对上述引擎文档结构的业务投影；当前数据库不约束 JSON 内部结构，依赖服务层 `sync_bindings` 与 `_service_matches_target` 校验。
