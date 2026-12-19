# 引擎实现对照评估：Console 数据建模与表关系优缺点

> 评估对象：`console/backend/app/models`、`app/schemas`、`app/services` 的数据建模与表关系。  
> 对照基线：`src/speech_to_speech` 的 PipelineSpec v2、配置解析、backend/model 注册与参数 schema 反射实现。  
> 结论：console 的文档模型与引擎结构总体同形，但存在多处“双源、软关联、硬编码元数据、运行时与编辑态分离”的结构性问题，建议按 P0/P1/P2 分阶段治理。

## 1. 引擎权威结构

| 引擎模块 | 权威概念 | 关键字段/函数 | 对 console 的约束 |
|---|---|---|---|
| [document.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/pipeline/spec/document.py) | `PipelineSpecV2` | `schema_version`、`models`、`blocks`、`nodes`、`runtime`、`pipelines` | console 的 `pipe_pipeline.document` 应保持同形 |
| [config.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/config.py) | `validate_config` / `resolve_config` | `blocks.<id>.kind/backend/settings`、`pipelines.<name>.stages/num_pipelines/options`、`ResolvedConfig`、`ResolvedStage` | console 参数路径必须能被引擎定位和解析 |
| [backend_registry.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/backend_registry.py) | `BackendSpec` | `name`、`kind`、`config_type`、`create_handler`、`vram_mb`、`capabilities` | backend 元数据应由引擎注册表派生 |
| [model_registry.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/model_registry.py) | `ModelCard` / `ModelRegistry` | `id`、`kind`、`backend_name`、`default_load_params`、`min_vram_gb` | 模型卡字段与默认加载参数必须通过引擎校验 |
| [model_cards.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/pipeline/spec/model_cards.py) | `param_schema_for` | 反射 `config_type` 字段生成 `{type, default, help, choices}` | `mdl_backend.param_schema` 的唯一生成口径 |
| [arguments_classes](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/arguments_classes) | 各 backend 参数 dataclass | `LanguageModelBaseArguments`、`OpenAITTS...`、`Qwen3TTS...` 等 | 参数类型、默认值、choices、hot 属性的源头 |

## 2. 引擎实现 ↔ Console 表/JSON 字段映射

```mermaid
flowchart LR
    subgraph ENG["speech_to_speech 引擎"]
        E1["PipelineSpecV2<br/>blocks/pipelines/runtime/nodes"]
        E2["validate_config / resolve_config"]
        E3["BackendSpec<br/>config_type"]
        E4["ModelCard<br/>default_load_params"]
        E5["param_schema_for<br/>dataclass 反射"]
        E6["ResolvedConfig<br/>ResolvedStage"]
    end
    subgraph CON["console 数据模型"]
        C1["pipe_pipeline.document<br/>is_template / profile"]
        C2["pipe_pipeline_model<br/>block_id/params/recommended"]
        C3["pipe_pipeline_service<br/>target/params/recommended"]
        C4["mdl_backend<br/>backend_name/param_schema"]
        C5["mdl_card<br/>model_id/backend_name/default_load_params"]
        C6["meta_catalog_entry<br/>stage/backend/name/effect/scope"]
        C7["cfg_profile_doc<br/>profile/document/env"]
        C8["cfg_machine_draft / cfg_agent_config_version / cfg_machine_value"]
    end

    E1 <-->|"结构同形"| C1
    E2 -->|"校验 blocks/pipelines"| C1
    E3 -->|"反射"| E5
    E5 -->|"写入"| C4
    E4 -->|"快照"| C5
    C4 -->|"双源/优先级"| C6
    C5 -->|"backend_name 校验"| C4
    C1 -->|"blocks.settings 镜像"| C2
    C1 -->|"target 软引用"| C3
    C1 -.->|"断点：无自动同步"| C7
    C7 -->|"渲染"| C8
    C8 -.->|"实际值漂移"| C6
    E6 -.->|"运行结果"| C1
    classDef broken stroke:#d33,stroke-dasharray: 5 5;
    class C7,C6 broken
```

图中红色虚线标出两个关键断点：

1. `pipe_pipeline.document`（编辑/模板态）与 `cfg_profile_doc.document`（运行时渲染基底）无自动同步；
2. `mdl_backend.param_schema` 与 `meta_catalog_entry` 对同一参数的类型/默认值/choices 存在双源。

## 3. 优点清单

### 3.1 文档结构直接复用引擎 v2 规范

- `pipe_pipeline.document` 保存完整 `PipelineSpecV2`，包括 `blocks.<id>.settings`、`pipelines.<name>.stages/options/num_pipelines`、`runtime`、`nodes`。
- 模板校验直接调用 `renderer_service.dump_yaml` + `pipe_validate_service.validate`，底层复用引擎 `validate_config` 与 `collect_diagnostics`；v1→v2 使用 `lift_v1_to_v2`。
- 优点：避免 console 自造一套与引擎不同的 DSL，引擎升级 schema 时 console 的校验/模板/编辑链路可同步受益。

### 3.2 backend 参数 schema 由引擎反射生成

- `mdl_backend.param_schema` 来自 `param_schema_for(spec.config_type, prefix=spec.config_prefix or name)`，字段类型/默认值/choices/help 与引擎 dataclass 一致。
- `mdl_card.default_load_params` 受 `ModelRegistry.validate` 约束：键必须属于 backend `config_type`，kind 必须匹配。
- 优点：参数元数据具有可验证的代码源头，前端与模型配置接口能给出较准确的默认值和取值域。

### 3.3 快照式注册表支持多机 agent 上报

- `mdl_provider`、`mdl_backend`、`mdl_card`、`mdl_service` 是 console 侧快照表，`mdl_registry_sync_service` 采用保守合并（只有上报成功的机器参与新增/移除/变更，冲突版本只报 drift，不挑选赢家）。
- 优点：多机采集不会反向修改引擎全局 `MODEL_REGISTRY`，保留管理字段 `managed_*` 不被同步覆盖。

### 3.4 模板绑定模型/服务解耦，支持推荐参数

- `pipe_pipeline_model` 按 `block_id` 绑定模型卡，`pipe_pipeline_service` 按 `target` 绑定服务；`get_bindings` 一次返回当前值、推荐值、偏离计数和候选服务。
- `MODEL_PRESETS`、`MODEL_ENV`、`SERVICE_PRESETS` 提供场景化推荐，`apply_recommended` 支持按模型/服务/全局一键应用。
- 优点：模板工作台可以在不改文档结构的前提下表达“块 → 模型卡 → 参数”和“目标 → 服务 → 启动参数”的绑定关系。

### 3.5 运行时下发形成基底—草稿—快照—实际值闭环

- `cfg_profile_doc` 提供 profile 基底，`cfg_machine_draft` 提供机器覆盖，`agent_config_service.render_target` 生成 `cfg_agent_config_version`，agent ack 后标记可回滚，上报值落入 `cfg_machine_value`。
- `renderer_service.split_patches` 与 `layout_service.is_env_bound` 共用判定，YAML 与 `.env` 分离，密钥不会写成 YAML 字面量。
- 优点：具备配置版本、etag、304、回滚、漂移计数和密钥掩码的完整运维闭环。

### 3.6 参数目录具备运维元数据与软删能力

- `meta_catalog_entry` 提供 `param_type`、`choices_json`、`effect`、`exposure`、`scope`、`risk`、`source_ref` 等，支持参数管理页的过滤、分层展示与 CRUD。
- 软删 + 部分唯一索引 + `catalog_service.invalidate()` / `_schema.invalidate()` 支持元数据在线维护。
- 优点：把“参数是什么、影响多大、谁能看”从代码注释提升为可查询数据。

## 4. 缺点清单（含证据与改造方向）

### D1. 运行时配置双源：`pipe_pipeline.document` 与 `cfg_profile_doc.document` 脱节

- **涉及表/字段**：`pipe_pipeline.document`、`pipe_pipeline.patch`、`cfg_profile_doc.document/env`。
- **引擎对应**：`config.py:validate_config/resolve_config` 需要完整文档；当前运行时渲染输入来自 `cfg_profile_doc`。
- **证据**：
  - [agent_config_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/agent_config_service.py) `render_target` 读取 `publish_flow_service.require_profile(profile)`（即 `cfg_profile_doc`），不读取 `pipe_pipeline.document`。
  - [pipe_document_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/pipe_document_service.py) 与 [pipe_template_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/pipe_template_service.py) 只写 `pipe_pipeline.document`；全仓检索 `CfgProfileDoc` 没有从 `pipe_pipeline` 同步写入的路径。
- **影响**：模板“用作草稿”或编辑器保存后，机器下发仍可能使用旧的 `cfg_profile_doc` 基底；控制台展示的管线与线上实际配置可能不一致。
- **改造方向**：明确 profile 管线行是编辑态单一事实源，增加“发布/同步到 `cfg_profile_doc`”链路，或让渲染直接读取 profile 行并保留 `cfg_profile_doc` 作为导入基底；用 revision/hash 检测漂移。

### D2. 参数元数据双源：`mdl_backend.param_schema` 与 `meta_catalog_entry`

- **涉及表/字段**：`mdl_backend.param_schema`、`meta_catalog_entry` 的 `param_type/default_value/choices_json/effect`。
- **引擎对应**：`arguments_classes` dataclass → `model_cards.py:param_schema_for` → `mdl_backend.param_schema`。
- **证据**：[mdl_model_config_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/mdl_model_config_service.py) 先取 `meta_catalog_entry`，再用 `param_schema` 补 synthetic 参数；[cfg_param_schema_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/cfg_param_schema_service.py) 优先读 `mdl_backend.param_schema`，目录仅兜底。
- **影响**：同一参数的类型/默认值/choices 在两处维护，优先级隐式；引擎 arguments 更新后若未同步目录，前端展示与校验可能不一致。
- **改造方向**：以引擎反射 schema 为类型/默认值/choices 的源头，目录只承载 `exposure/scope/risk/effect/category` 等运维元数据；或通过生成/校验任务保证两者一致，禁止人工在目录中重复维护类型默认值。

### D3. backend 标识不统一

- **涉及表/字段**：`mdl_backend.backend_name`（`kind.name`）、`meta_catalog_entry.backend`（短名/别名）、`pipe_pipeline_model.backend_name`（`kind.backend`）。
- **引擎对应**：`BackendSpec` 注册在 `STT_BACKENDS/LLM_BACKENDS/TTS_BACKENDS/VAD_BACKENDS`，键是短名，模型卡使用 `backend_name`（短名）；console 目录存在 `openai_compatible`、`voxcpm2` 等旧别名。
- **证据**：[mdl_model_config_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/mdl_model_config_service.py) 的 `BACKEND_ALIASES`、`normalize_backend_key`；[pipe_binding_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/pipe_binding_service.py) `_backend_fields` 直接用 `f"{kind}.{backend}"` 查询。
- **影响**：别名兼容分散在多个服务；新增 backend 或改名时容易漏配；数据库无法约束 `mdl_card.backend_name` 与目录 backend 的一致性。
- **改造方向**：定义 canonical `backend_key = kind.name`，在入库边界完成别名归一；模型、目录、模板统一引用 canonical key；别名表只保留在导入/兼容层。

### D4. 服务/全局参数元数据缺失，硬编码在服务层

- **涉及表/字段**：无独立表；`pipe_binding_service.SERVICE_PRESETS`、`GLOBALS`；`mdl_service.reg_info`、`mdl_deployment.startup_params`。
- **引擎对应**：服务启动参数（`ModuleArguments`、`RealtimeServerArguments` 等）与 pipeline 参数在引擎 arguments 中定义，但 console 没有对应元数据表。
- **证据**：[pipe_binding_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/pipe_binding_service.py) `SERVICE_PRESETS`、`NODE_SERVICE_KINDS`、`GLOBALS` 为硬编码 dict/list；`mdl_service.reg_info`、`mdl_deployment.startup_params` 为自由 JSON。
- **影响**：新增服务类型/参数无法通过配置扩展；无法统一做参数类型校验、暴露级别、风险说明和分类展示；服务参数与引擎 arguments 可能漂移。
- **改造方向**：新增服务参数元数据（可按 `(kind, engine)` 维度建表，或扩展 `meta_catalog_entry` 增加 service 维度），由引擎参数定义生成初始目录；全局参数同样纳入统一目录表并保留 group/scope 分类。

### D5. 文档内多态引用缺少数据库约束

- **涉及表/字段**：`pipe_pipeline_model.block_id`、`pipe_pipeline_service.target`、`pipe_pipeline.template_id`、`bas_machine.profile`。
- **引擎对应**：`blocks`、`nodes`、`pipelines` 是 JSON 内的 map；`target` 可指向 `@process`/block/node。
- **证据**：`pipe_pipeline_model.block_id` 无 FK；`pipe_pipeline_service.target` 无 FK；`pipe_pipeline.template_id` 无 FK；`bas_machine.profile` 与 `pipe_pipeline.profile` 无 FK。
- **影响**：JSON 结构改动或删除 block/node 后，绑定行/模板引用可能悬空；只能依赖 `sync_bindings`、`_service_matches_target`、删除守卫等业务代码补救。
- **改造方向**：对 `template_id` 增加自引用 FK（`SET NULL`/`RESTRICT` 按语义选择）；`profile` 增加存在性校验或 profile 注册表；对 `block_id/target` 增加保存前校验与孤儿清理任务；必要时拆出 block/node 关系表。

### D6. 模板参数双写与推荐快照漂移

- **涉及表/字段**：`pipe_pipeline.document.blocks.<id>.settings`、`pipe_pipeline_model.params`、`pipe_pipeline_model.recommended`。
- **引擎对应**：引擎只认 `blocks.<id>.settings`（`config.py:resolve_config`），不认绑定表。
- **证据**：[pipe_binding_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/pipe_binding_service.py) `put_model_binding` 同时写 document 与绑定表；`sync_bindings` 以 document 为源重建 `params`，`recommended` 由当前 `_model_reco` 计算后落库。
- **影响**：document 是实际生效源，`params` 只是镜像，若存在绕过 `put_model_binding` 的文档更新路径，镜像可能滞后；`recommended` 落库快照会随 backend schema/模型卡默认值变化而过期。
- **改造方向**：明确 document 为唯一事实源，`params` 改为只读投影或增加 `params_hash` 校验；`recommended` 改为按需计算或存 `schema_version`/计算时间并在读取时校验新鲜度。

### D7. 模板应用到草稿不复制绑定与服务参数

- **涉及表/字段**：`pipe_template_service.apply_draft`、`pipe_pipeline_model`、`pipe_pipeline_service`。
- **证据**：[pipe_template_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/pipe_template_service.py) `apply_draft` 只执行 `row.document = tpl.document`、`row.template_id = tpl.id`、`row.revision += 1`，没有复制绑定表行。
- **影响**：模板上配置的模型绑定、服务绑定、服务 `params` 在目标 profile 行丢失；模板工作台展示完整，应用后 profile 不完整。
- **改造方向**：在 `apply_draft` 内复制绑定行（或根据 document 重新 `sync_bindings` 并复制服务 `params`），同时处理目标 profile 已有绑定的替换与清理。

### D8. 约束与枚举不一致

- **D8-1 effect 枚举**：`meta_catalog.py` 的 `EFFECTS = ("startup", "hot", "both")`；`cfg_template_service.normalize_fields` 判断 `entry.effect in ("hot", "start+hot")`，`both` 不会被视为 hot。
- **D8-2 可空 backend 唯一索引**：`meta_catalog_entry` 部分唯一索引包含 `backend`，而 `backend` 可空；SQL 标准下 NULL 互不相等，`backend IS NULL` 的通用参数可重复插入。
- **D8-3 FK 与非空冲突**：`mdl_service.machine_id`、`mdl_card.backend_name` 为 `nullable=False` 且 FK `ondelete="SET NULL"`，删除父行时会尝试写 NULL 而违反非空约束。
- **D8-4 服务参数无 revision**：`put_service_binding` 不校验/递增 `pipe_pipeline.revision`，并发更新服务参数可能静默覆盖。
- **改造方向**：统一 effect 枚举并集中校验；使用表达式唯一索引或非空 `backend_key`；FK 改为可空或 `RESTRICT`；服务绑定增加 revision/CAS 或独立版本字段。

### D9. 查询性能与 N+1 风险

- **证据**：
  - [pipe_template_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/pipe_template_service.py) `machines_resolving_to_profiles` 遍历全部 `BasMachine`，每台调用 `resolve_machine_profile`（可触发集群查询）；`usage_summary` 每个模板查询引用行并再次计算机器数。
  - [pipe_binding_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/pipe_binding_service.py) `get_bindings` 对每个 block 调用 `_backend_fields` 查询 `mdl_backend`、按 `model_id` 查询 `mdl_card`；`sync_bindings` 对每个 block 类似查询。
  - `mdl_model_config_service._catalog_entries` 每次调用 `catalog_service.load()`（有 2 秒缓存，但循环中仍会重复构造过滤结果）。
- **影响**：模板数量、机器数量、block 数量增长后列表/详情接口查询次数线性放大。
- **改造方向**：批量预加载 `mdl_backend`/`mdl_card`/`mdl_service` 映射；`resolve_machine_profile` 批量传入集群 map；模板列表 usage 改为一次聚合查询；补充 `pipe_pipeline(is_template, profile)`、`pipe_pipeline(template_id)`、`pipe_pipeline_model(pipeline_id)`、`pipe_pipeline_service(pipeline_id)` 等复合索引；在单次请求内缓存目录过滤结果。

### D10. 两套模板并存，职责重叠

- **涉及表/字段**：`pipe_pipeline(is_template=true)` 与 `cfg_template`。
- **证据**：[cfg_template.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/cfg_template.py) 定义独立的参数模板；[pipe_pipeline.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/pipe_pipeline.py) 同时承载管线模板。
- **影响**：模板列表/分类/字段校验存在两套口径；`cfg_template` 的 `fields_json` 与管线模板的 document/绑定表无法互通；用户难以判断在哪维护。
- **改造方向**：明确 `cfg_template` 为参数片段模板（仅用于参数级复用），管线模板负责完整管线与模型/服务绑定；或提供迁移路径将 `cfg_template` 合并为管线模板的全局参数片段，统一入口与分类。

### D11. 模型能力元数据未建模（音色/情感/语言/方言/语速）`[新增-2026-12-17]`

- **涉及表/字段**：`mdl_card` 仅有 `kinds/backend_name/default_load_params/service_tags`，缺少音色、情感、语言、方言、语速能力字段；`meta_catalog_entry` 无能力维度/依赖/互斥元数据；`pipe_pipeline_model` 无能力快照。
- **引擎对应**：引擎 `arguments_classes` 中已存在 TTS/STT/LLM 的语言、情感、语速、音色相关参数（如 `tts.speed`、`tts.emotion`、TTS instructions、`stt.language`），但 console 未把“模型支持范围”提升为模型卡元数据。
- **影响**：模型选择界面无法按能力筛选；参数面板只能展示后端参数，无法提示/阻止不支持的能力；预览与模板绑定缺少统一校验；模型能力变更后模板参数无漂移提示。
- **改造方向**：按 [model-metadata-extension-design.md](./model-metadata-extension-design.md) 为 `mdl_card` 增加五维能力 JSON，为目录增加 `capability_key/value_source/depends_on/mutex_group/default_policy/unit/step/ui_group`，为绑定增加 `capability_snapshot/model_metadata_version`，统一 `capability_validator`。

## 5. 结论矩阵

| 编号 | 问题 | 引擎对齐度 | 优先级 | 建议目标形态 |
|---|---|---|---|---|
| D1 | 编辑态与运行时基底双源 | 低（引擎输入应为单一文档） | P0 | profile 管线行发布/同步到 `cfg_profile_doc`，或渲染直接读取 profile 行 |
| D2 | backend schema 与目录双源 | 中（schema 有引擎源头，目录有运维元数据） | P0 | schema 管类型/默认值/choices，目录管 exposure/scope/risk/category |
| D8 | 枚举/唯一索引/FK 约束不一致 | 中（反映建模严谨度） | P0 | 修正约束与枚举，增加迁移校验 |
| D7 | `apply_draft` 不复制绑定/服务参数 | 中（模板应用完整性） | P1 | 复制绑定或重建投影，保证 profile 行完整 |
| D4 | 服务/全局参数元数据硬编码 | 低（引擎 arguments 未映射到表） | P1 | 新增服务/全局参数元数据表或扩展目录表 |
| D3 | backend 标识不统一 | 中（引擎用短名，console 用 kind.name） | P1 | canonical backend key + 别名边界归一 |
| D5 | 多态引用/软关联无约束 | 中（引擎 JSON map 天然多态） | P1 | 自引用 FK + 保存前校验 + 孤儿清理 |
| D6 | 模板参数双写/推荐快照过期 | 中（document 是引擎输入） | P1 | document 单一事实源，绑定表只读投影/按需计算推荐 |
| D10 | 两套模板职责重叠 | 低（console 自身模型） | P2 | 明确职责或迁移合并 |
| D9 | 查询 N+1/缺复合索引 | 高（性能优化） | P2 | 批量预加载 + 复合索引 + 请求内缓存 |
| D11 | 模型能力元数据未建模（音色/情感/语言/方言/语速） | 低（引擎参数已有，console 缺模型级声明） | P1 | 五维能力 JSON + 目录能力元数据 + 绑定快照 + 统一校验器 |
